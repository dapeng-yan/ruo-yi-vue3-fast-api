from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from config.get_db import get_db
from module_admin.aspect.interface_auth import CheckUserInterfaceAuth
from module_admin.entity.vo.asset_vo import AssetCreateModel, AssetStatus
from module_admin.service.asset_service import AssetService
from module_admin.service.login_service import LoginService
from utils.log_util import logger
from utils.response_util import ResponseUtil


assetController = APIRouter(prefix='/system/asset', dependencies=[Depends(LoginService.get_current_user)])


@assetController.get('/list', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:list'))])
async def list_assets(
    status: Optional[AssetStatus] = Query(None),
    page_num: int = Query(1, alias='pageNum', ge=1),
    page_size: int = Query(10, alias='pageSize', ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    page = await AssetService.list_assets(db, status, page_num, page_size)
    return ResponseUtil.success(model_content=page)


@assetController.get('/{asset_id}', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:query'))])
async def get_asset(asset_id: int = Path(..., gt=0), db: AsyncSession = Depends(get_db)):
    asset = await AssetService.get_detail(db, asset_id)
    if asset is None:
        logger.warning('查询资产详情失败：资产 {} 不存在', asset_id)
        return ResponseUtil.failure(msg='资产不存在')
    return ResponseUtil.success(data=asset)


@assetController.post('', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:add'))])
async def add_asset(payload: AssetCreateModel, db: AsyncSession = Depends(get_db)):
    asset = await AssetService.create(db, payload)
    return ResponseUtil.success(msg='新增成功', data=asset)


@assetController.put('/{asset_id}/retire', dependencies=[Depends(CheckUserInterfaceAuth('system:asset:edit'))])
async def retire_asset(asset_id: int = Path(..., gt=0), db: AsyncSession = Depends(get_db)):
    result = await AssetService.retire(db, asset_id)
    if not result.is_success:
        logger.warning('报废资产 {} 失败：{}', asset_id, result.message)
        return ResponseUtil.failure(msg=result.message)
    return ResponseUtil.success(msg=result.message)
