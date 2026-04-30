import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FoodRecord(Base):
    __tablename__ = "food_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    meal_type: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_text: Mapped[str] = mapped_column(String(500), nullable=False)
    parsed_foods: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    nutrition: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    calories_est: Mapped[float | None] = mapped_column(Float, nullable=True)
    protein_est: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbs_est: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_est: Mapped[float | None] = mapped_column(Float, nullable=True)
    fiber_est: Mapped[float | None] = mapped_column(Float, nullable=True)
    health_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
