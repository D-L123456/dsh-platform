from datetime import datetime, date
from typing import Optional, List
from pydantic import BaseModel


class UserBase(BaseModel):
    name: str
    class_name: Optional[str] = None
    direction: Optional[str] = "数据库开发"


class UserCreate(UserBase):
    pass


class UserUpdate(BaseModel):
    name: Optional[str] = None
    class_name: Optional[str] = None
    direction: Optional[str] = None


class UserResponse(UserBase):
    id: int
    role: str = "student"
    progress: int = 0
    stars: int = 0
    total_study_time: int = 0
    consecutive_days: int = 0
    last_study_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class UserStats(BaseModel):
    total_study_time: int
    consecutive_days: int
    completed_tasks: int
    achievements_count: int