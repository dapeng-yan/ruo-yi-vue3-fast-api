import unittest
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from config.get_db import get_db
from exceptions.handle import handle_exception
from module_admin.controller.asset_controller import assetController
from module_admin.entity.do.asset_do import OfficeAsset
from module_admin.service.login_service import LoginService


class AssetApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine('sqlite+aiosqlite://')
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as connection:
            await connection.run_sync(OfficeAsset.__table__.create)
        session_factory = async_sessionmaker(engine)

        async def test_db():
            async with session_factory() as session:
                yield session

        self.permissions = ['system:asset:add', 'system:asset:list', 'system:asset:query', 'system:asset:edit']
        app = FastAPI()
        handle_exception(app)
        app.include_router(assetController)
        app.dependency_overrides[get_db] = test_db
        app.dependency_overrides[LoginService.get_current_user] = lambda: SimpleNamespace(permissions=self.permissions)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)
        self.url = '/system/asset'

    async def test_create_detail_paginate_and_retire(self):
        first = (await self.client.post(self.url, json={'assetName': '  Monitor  '})).json()['data']
        second = (await self.client.post(self.url, json={'assetName': 'Keyboard'})).json()['data']
        self.assertEqual((first['assetName'], first['status']), ('Monitor', 'active'))

        page = (await self.client.get(f'{self.url}/list', params={'status': 'active', 'pageSize': 1})).json()
        self.assertEqual((page['total'], page['pageNum'], page['pageSize'], page['hasNext']), (2, 1, 1, True))
        self.assertEqual([row['assetId'] for row in page['rows']], [second['assetId']])
        page = (await self.client.get(f'{self.url}/list', params={'pageNum': 2, 'pageSize': 1})).json()
        self.assertEqual([row['assetId'] for row in page['rows']], [first['assetId']])
        self.assertFalse(page['hasNext'])

        url = f"{self.url}/{first['assetId']}"
        self.assertTrue((await self.client.put(f'{url}/retire')).json()['success'])
        self.assertEqual((await self.client.get(url)).json()['data']['status'], 'retired')
        self.assertEqual((await self.client.put(f'{url}/retire')).json()['code'], 601)
        retired = (await self.client.get(f'{self.url}/list', params={'status': 'retired'})).json()
        self.assertEqual([row['assetId'] for row in retired['rows']], [first['assetId']])

    async def test_validation_missing_and_permissions(self):
        for payload in ({'assetName': '   '}, {'assetName': 'x' * 101}, {'assetName': 'Monitor', 'status': 'retired'}):
            self.assertEqual((await self.client.post(self.url, json=payload)).status_code, 422)
        for params in ({'pageNum': 0}, {'pageSize': 101}, {'status': 'unknown'}):
            self.assertEqual((await self.client.get(f'{self.url}/list', params=params)).status_code, 422)
        self.assertEqual((await self.client.get(f'{self.url}/999')).json()['code'], 601)
        self.assertEqual((await self.client.put(f'{self.url}/999/retire')).json()['code'], 601)
        self.permissions.remove('system:asset:add')
        self.assertEqual((await self.client.post(self.url, json={'assetName': 'Monitor'})).json()['code'], 403)
        self.assertEqual((await self.client.get(f'{self.url}/list')).json()['total'], 0)
