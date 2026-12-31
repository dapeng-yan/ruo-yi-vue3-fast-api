from typing import Optional

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from module_admin.dao.asset_dao import AssetDao
from module_admin.entity.vo.asset_vo import AssetCreateModel, AssetModel, AssetPageModel, AssetStatus
from module_admin.entity.vo.common_vo import CrudResponseModel


class AssetService:
    @staticmethod
    async def create(db: AsyncSession, payload: AssetCreateModel) -> AssetModel:
        try:
            asset = await AssetDao.create(db, payload.asset_name)
            result = AssetModel.model_validate(asset)
            await db.commit()
        except (SQLAlchemyError, ValidationError):
            await db.rollback()
            raise
        return result

    @staticmethod
    async def get_detail(db: AsyncSession, asset_id: int) -> Optional[AssetModel]:
        asset = await AssetDao.get_by_id(db, asset_id)
        return AssetModel.model_validate(asset) if asset is not None else None

    @staticmethod
    async def list_assets(db: AsyncSession, status: Optional[AssetStatus], page_num: int,
                          page_size: int) -> AssetPageModel:
        rows, total = await AssetDao.list_assets(db, status, page_num, page_size)
        return AssetPageModel(
            rows=[AssetModel.model_validate(asset) for asset in rows],
            total=total, page_num=page_num, page_size=page_size, has_next=page_num * page_size < total,
        )

    @staticmethod
    async def retire(db: AsyncSession, asset_id: int) -> CrudResponseModel:
        try:
            asset = await AssetDao.get_by_id(db, asset_id, for_update=True)
            if asset is None or asset.status != 'active':
                await db.rollback()
                message = '资产不存在' if asset is None else '资产已报废'
                return CrudResponseModel(is_success=False, message=message)
            asset.status = 'retired'
            await db.commit()
        except SQLAlchemyError:
            await db.rollback()
            raise
        return CrudResponseModel(is_success=True, message='报废成功')
