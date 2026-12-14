from datetime import datetime, date
from uuid import UUID
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field, model_validator

class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1,max_length=4000)

class Planning(BaseModel):
    day: Literal["today","tomorrow","weekend","next_week","this_week","this_month","next_month"] = "next_week"
    after_hour: int = Field(default=0,ge=0,le=23)
    duration_hours: int = Field(default=2,ge=1,le=8)
    end_hour: int = Field(default=21,ge=1,le=23)
    kind: Literal["general","dinner","birthday","me_time","relax"] = "general"
    majority: bool = False
    guest_names: list[str] = Field(default_factory=list,max_length=499)
    guest_ids: list[UUID] = Field(default_factory=list,max_length=499)
    title: str = Field(default="",max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    @model_validator(mode="after")
    def bounds(self):
        if self.start_date and not self.end_date: self.end_date = self.start_date
        if bool(self.start_date)!=bool(self.end_date) or (self.start_date and (self.end_date < self.start_date or (self.end_date-self.start_date).days>30)):
            raise ValueError("Planning range must be at most 31 days")
        return self
    location: str = Field(default="",max_length=500)

class EventFilter(BaseModel):
    category: Literal['all','birthday','wedding','baby_shower','anniversary','party'] = 'all'
    period: Literal['all','upcoming','this_week','next_week','this_month','custom'] = 'all'
    start_date: date | None = None
    end_date: date | None = None
    @model_validator(mode='after')
    def dates(self):
        if self.period == 'custom':
            if not self.start_date or not self.end_date or self.end_date < self.start_date or (self.end_date-self.start_date).days > 366 or self.end_date.year >= 9999:
                raise ValueError('Choose a valid date range of up to 367 days')
        return self

class Question(BaseModel):
    conversation_id: UUID | None = None
    history: list[HistoryTurn] = Field(default_factory=list,max_length=12)
    message: str = Field(min_length=1,max_length=2000)
    action: Literal["this_week","next_week","celebrations","plan_dinner","plan_smart"] | None = None
    planning: Planning | None = None
    planning_context: Planning | None = None
    event_filter: EventFilter | None = None
    event_id: UUID | None = None
    timezone: str = 'UTC'
    @model_validator(mode='after')
    def zone(self):
        if self.action in ("plan_dinner","plan_smart") and self.planning is None: raise ValueError("Planning parameters required")
        try: ZoneInfo(self.timezone)
        except Exception: raise ValueError('Invalid IANA timezone')
        return self

class Draft(BaseModel):
    eventType: Literal["NORMAL", "ME_TIME"] = "NORMAL"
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
