import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DailyReport(Base):
    __tablename__ = "daily_reports"
    __table_args__ = (UniqueConstraint("user_id", "report_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    report_date: Mapped[date] = mapped_column(nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[Any] = mapped_column(JSONB, nullable=True)
    nutrition: Mapped[Any] = mapped_column(JSONB, nullable=True)
    highlights: Mapped[Any] = mapped_column(JSONB, nullable=True)
    concerns: Mapped[Any] = mapped_column(JSONB, nullable=True)
    suggestions: Mapped[Any] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
