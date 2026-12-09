from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import Field
from backend.common.contract import InputModel


class CameraInput(InputModel):
    name: str = Field(min_length=1,max_length=100)
    source_url: str
    site_id: UUID
    target_fps: int = Field(default=30,ge=1,le=30)
    width: int = Field(default=640,ge=160,le=1920)
    height: int = Field(default=360,ge=90,le=1080)



class CameraPatch(InputModel):
    name: str | None = Field(default=None,min_length=1,max_length=100)
    source_url: str | None = None
    site_id: UUID | None = None
    target_fps: int | None = Field(default=None,ge=1,le=30)
    width: int | None = Field(default=None,ge=160,le=1920)
    height: int | None = Field(default=None,ge=90,le=1080)



class PolicyInput(InputModel):
    if_match_version: int = Field(ge=1)
    record_mode: Literal['continuous','event']
    retention_days: int = Field(ge=1,le=365)



class EstimateInput(InputModel):
    cameras: int = Field(ge=0)
    bitrate_mbps: float = Field(gt=0,le=30)
    retention_days: int = Field(ge=1)
    record_mode: Literal['continuous','event']
    event_duty_cycle: float = Field(default=0.15,ge=0,le=1)
    archive_tb: float = Field(default=0,ge=0)
    egress_tb: float = Field(default=0,ge=0)



class UsageInput(InputModel):
    tenant_id: UUID
    event_key: str = Field(min_length=1,max_length=128)
    camera_id: UUID | None = None
    occurred_at: datetime
    hot_delta_bytes: int = 0
    archive_delta_bytes: int = 0
    egress_bytes: int = Field(default=0,ge=0)
    policy_version: int = Field(ge=1)

