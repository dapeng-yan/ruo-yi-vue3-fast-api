from datetime import datetime
from typing import Annotated, List, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints
from pydantic.alias_generators import to_camel


AssetStatus = Literal['active', 'retired']
AssetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class AssetCreateModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, extra='forbid')

    asset_name: AssetName


class AssetModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    asset_id: int
    asset_name: str
    status: AssetStatus
    create_time: datetime


class AssetPageModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    rows: List[AssetModel]
    total: int
    page_num: int
    page_size: int
    has_next: bool
