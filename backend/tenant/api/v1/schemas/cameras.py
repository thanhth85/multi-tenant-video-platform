from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import Field
from backend.shared.contracts.base import InputModel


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



