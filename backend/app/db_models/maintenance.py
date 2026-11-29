"""Эксплуатация: задачи ТОиР и повторяющиеся графики."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field, SQLModel

from .base import TimestampMixin, enum_type, timestamp_field
from .enums import JobStatus, Recurrence


class MaintenanceSchedule(SQLModel, table=True):
    """Повторяющийся график работ (уборка, ТО, поверки)."""

    __tablename__ = "maintenance_schedules"
    __table_args__ = (
        CheckConstraint(
            "recurrence IN ('daily', 'weekly', 'monthly', 'quarterly', 'yearly')"
        ),
        Index("idx_schedules_next_run", "next_run", postgresql_where=text("is_active")),
        Index("idx_schedules_ops", "ops_index"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    job_category: str = Field(max_length=100)
    supplier_id: int | None = Field(default=None, foreign_key="suppliers.id")
    equipment_id: int | None = Field(default=None, foreign_key="equipment.id")
    meter_id: int | None = Field(default=None, foreign_key="meters.id")
    recurrence: Recurrence = Field(
        sa_type=enum_type(Recurrence, "recurrence"),
    )
    interval_value: int = Field(default=1, gt=0)
    planned_cost_rub: float | None = None
    next_run: date
    is_active: bool = True
    created_at: datetime | None = timestamp_field()


class MaintenanceJob(TimestampMixin, table=True):
    """Конкретная задача: плановая/фактическая дата, стоимость, статус."""

    __tablename__ = "maintenance_jobs"
    __table_args__ = (
        CheckConstraint("cost_rub IS NULL OR cost_rub >= 0"),
        Index("idx_maintenance_ops", "ops_index"),
        Index("idx_maintenance_planned", "planned_date", "status"),
        Index("idx_maintenance_equipment", "equipment_id"),
        Index("idx_maintenance_meter", "meter_id"),
        Index("idx_maintenance_schedule", "schedule_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ops_index: str = Field(foreign_key="ops_passports.ops_index", ondelete="RESTRICT")
    schedule_id: int | None = Field(
        default=None, foreign_key="maintenance_schedules.id"
    )
    supplier_id: int | None = Field(default=None, foreign_key="suppliers.id")
    equipment_id: int | None = Field(default=None, foreign_key="equipment.id")
    meter_id: int | None = Field(default=None, foreign_key="meters.id")
    job_category: str = Field(max_length=100)
    planned_date: date | None = None
    actual_date: date | None = None
    planned_cost_rub: float | None = None
    cost_rub: float | None = None
    status: JobStatus = Field(
        default=JobStatus.PLANNED,
        sa_type=enum_type(JobStatus, "jobstatus"),
    )
    completed_by: int | None = None
    notes: str | None = None
