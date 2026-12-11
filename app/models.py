from datetime import datetime
from uuid import UUID
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field, model_validator

class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1,max_length=4000)

class Planning(BaseModel):
    day: Literal["today","tomorrow","weekend","next_week"]
    after_hour: Literal[0,17,18,19]
    duration_hours: Literal[1,2,3]
    location: str = Field(default="",max_length=500)

class Question(BaseModel):
    history: list[HistoryTurn] = Field(default_factory=list,max_length=12)
    message: str = Field(min_length=1,max_length=2000)
    action: Literal["this_week","next_week","celebrations","plan_dinner"] | None = None
    planning: Planning | None = None
    event_id: UUID | None = None
    timezone: str = 'UTC'
    @model_validator(mode='after')
    def zone(self):
        if self.action=="plan_dinner" and self.planning is None: raise ValueError("Planning parameters required")
        try: ZoneInfo(self.timezone)
        except Exception: raise ValueError('Invalid IANA timezone')
        return self

class Draft(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    description: str = Field(default='',max_length=2000)
    location: str = Field(default='',max_length=500)
    startTime: datetime
    endTime: datetime
    timezone: str
    guest_ids: list[UUID] = Field(default_factory=list,max_length=499)
    guest_names: list[str] = Field(default_factory=list,max_length=499)
    @model_validator(mode='after')
    def validate_times(self):
        if not self.startTime.tzinfo or not self.endTime.tzinfo or self.endTime <= self.startTime:
            raise ValueError('Use offset-aware times and end after start')
        ZoneInfo(self.timezone)
        return self
