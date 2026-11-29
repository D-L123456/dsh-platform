from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel


class TaskBase(BaseModel):
    id: str
    name: str
    level: int
    description: Optional[str] = None
    hint: Optional[str] = None
    knowledge_points: Optional[List[str]] = None
    template: Optional[str] = None
    stars: int = 1


class TaskCreate(TaskBase):
    pass


class TaskResponse(TaskBase):
    created_at: datetime
    
    class Config:
        from_attributes = True


class TaskSubmit(BaseModel):
    sql_code: str


class UserTaskResponse(BaseModel):
    task_id: str
    task_name: str
    level: int
    is_completed: bool
    completed_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class TaskGroup(BaseModel):
    level: int
    title: str
    stars: int
    tasks: List[TaskResponse]