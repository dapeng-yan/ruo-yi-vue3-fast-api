from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from module_admin.entity.do.asset_do import OfficeAsset
from module_admin.entity.vo.asset_vo import AssetStatus


class AssetDao:
    @staticmethod
    async def create(db: AsyncSession, asset_name: str) -> OfficeAsset:
        asset = OfficeAsset(asset_name=asset_name)
        db.add(asset)
        await db.flush()
        return asset

    @staticmethod
    async def get_by_id(db: AsyncSession, asset_id: int, for_update: bool = False) -> Optional[OfficeAsset]:
        query = select(OfficeAsset).where(OfficeAsset.asset_id == asset_id)
        if for_update:
            query = query.with_for_update()
        return await db.scalar(query)

    @staticmethod
    async def list_assets(db: AsyncSession, status: Optional[AssetStatus], page_num: int,
                          page_size: int) -> tuple[list[OfficeAsset], int]:
        query = select(OfficeAsset)
        if status is not None:
            query = query.where(OfficeAsset.status == status)
        total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
        rows = await db.scalars(
            query.order_by(OfficeAsset.asset_id.desc()).offset((page_num - 1) * page_size).limit(page_size)
        )
        return list(rows), total
