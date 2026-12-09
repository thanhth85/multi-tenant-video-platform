from typing import Literal
from pydantic import Field
from backend.shared.contracts.base import InputModel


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



