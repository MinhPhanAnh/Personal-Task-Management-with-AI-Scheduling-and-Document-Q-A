from datetime import date as Date, datetime, time, timedelta
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .auth import Session, current_session, writable_session
from .db import pool
from .settings import TIME_ZONE

router = APIRouter(prefix='/tasks')
MAX_TASK_BATCH = 31


class Priority(StrEnum):
    none = 'none'
    low = 'low'
    high = 'high'
    urgent = 'urgent'


class TaskFields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default='', max_length=4000)
    priority: Priority = Priority.none
    date: Date | None = None
    all_day: bool = False
    start_time: str | None = None
    end_time: str | None = None

    @field_validator('date')
    @classmethod
    def valid_day(cls, value: Date | None):
        if value and not 1900 <= value.year <= 9998:
            raise ValueError('Ngày phải nằm trong khoảng từ năm 1900 đến năm 9998.')
        return value

    @field_validator('start_time', 'end_time')
    @classmethod
    def quarter_hour(cls, value, info):
        if value is None or (value == '24:00' and info.field_name == 'end_time'):
            return value
        try:
            parsed = time.fromisoformat(value)
        except ValueError as exc:
            raise ValueError('Giờ phải có dạng HH:MM.') from exc
        if value != parsed.strftime('%H:%M') or parsed.minute % 15:
            raise ValueError('Giờ phải nằm trên mốc 15 phút.')
        return value

    @model_validator(mode='after')
    def consistent_times(self) -> Self:
        if self.all_day and (self.start_time or self.end_time):
            raise ValueError('Việc cả ngày chỉ cần ngày.')
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValueError('Giờ kết thúc phải sau giờ bắt đầu ít nhất 15 phút.')
        return self


class TaskInput(TaskFields):
    @model_validator(mode='after')
    def scheduled(self) -> Self:
        if not self.date:
            raise ValueError('Hãy chọn ngày cho công việc.')
        if not self.all_day and not (self.start_time and self.end_time):
            raise ValueError('Hãy chọn giờ bắt đầu và giờ kết thúc.')
        return self


class Completion(BaseModel):
    completed: bool


def at(day: Date, clock='00:00') -> datetime:
    if clock == '24:00':
        day += timedelta(days=1)
        clock = '00:00'
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=TIME_ZONE)


def columns(task: TaskInput) -> tuple:
    if task.all_day:
        return task.title, task.description, task.priority, task.date, None, None
    return task.title, task.description, task.priority, None, at(task.date, task.start_time), at(task.date, task.end_time)


def public_task(row: dict) -> dict:
    result = {key: row[key] for key in ('id', 'title', 'description', 'priority', 'completed')}
    if row['day'] is not None:
        return {**result, 'date': row['day'], 'all_day': True, 'start_time': None, 'end_time': None}
    start = row['start_at'].astimezone(TIME_ZONE)
    end = row['end_at'].astimezone(TIME_ZONE)
    return {**result, 'date': start.date(), 'all_day': False, 'start_time': start.strftime('%H:%M'),
            'end_time': end.strftime('%H:%M') if end.date() == start.date() else '24:00'}


@router.get('')
def list_tasks(start: Date, end: Date, session: Session = Depends(current_session)):
    if not 0 < (end - start).days <= 62:
        raise HTTPException(422, 'Khoảng thời gian phải dài từ 1 đến 62 ngày.')
    with pool.connection() as conn:
        rows = conn.execute('''
            SELECT * FROM tasks WHERE user_id = %s AND ((day >= %s AND day < %s)
                OR (start_at >= %s AND start_at < %s))
            ORDER BY COALESCE(day, (start_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date), start_at NULLS FIRST, id
        ''', (session.user_id, start, end, at(start), at(end))).fetchall()
    return [public_task(row) for row in rows]


@router.post('', status_code=201)
def create_task(task: TaskInput, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        return insert_task(conn, task, session.user_id)


def insert_task(conn, task: TaskInput, user_id: UUID):
    row = conn.execute('''
        INSERT INTO tasks (title, description, priority, day, start_at, end_at, user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *
    ''', (*columns(task), user_id)).fetchone()
    return public_task(row)


@router.post('/batch', status_code=201)
def create_tasks(tasks: Annotated[list[TaskInput], Body(min_length=1, max_length=MAX_TASK_BATCH)],
                 session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        return [insert_task(conn, task, session.user_id) for task in tasks]


@router.put('/{task_id}')
def edit_task(task_id: UUID, task: TaskInput, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        row = conn.execute('''
            UPDATE tasks SET title=%s, description=%s, priority=%s, day=%s, start_at=%s, end_at=%s
            WHERE id=%s AND user_id=%s RETURNING *
        ''', (*columns(task), task_id, session.user_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Không tìm thấy công việc.')
    return public_task(row)


@router.patch('/{task_id}/completion')
def complete_task(task_id: UUID, value: Completion, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        row = conn.execute('UPDATE tasks SET completed=%s WHERE id=%s AND user_id=%s RETURNING *',
                           (value.completed, task_id, session.user_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Không tìm thấy công việc.')
    return public_task(row)


@router.delete('/{task_id}', status_code=204)
def delete_task(task_id: UUID, session: Session = Depends(writable_session)):
    with pool.connection() as conn:
        deleted = conn.execute('DELETE FROM tasks WHERE id=%s AND user_id=%s', (task_id, session.user_id))
        if not deleted.rowcount:
            raise HTTPException(404, 'Không tìm thấy công việc.')
    return Response(status_code=204)
