from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from config.database import Base


class OfficeAsset(Base):
    __tablename__ = 'sys_office_asset'

    asset_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(7), nullable=False, default='active')
    create_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
