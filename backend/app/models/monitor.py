from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Monitor(Base, TimestampMixin):
    __tablename__ = "monitors"
    __table_args__ = (
        CheckConstraint("interval_seconds >= 30", name="ck_monitors_interval_min"),
        CheckConstraint("timeout_seconds >= 1 AND timeout_seconds <= 60", name="ck_monitors_timeout_range"),
        CheckConstraint("check_type IN ('http','https','tcp','ping')", name="ck_monitors_check_type"),
        CheckConstraint("current_status IN ('ONLINE','OFFLINE','WARNING','UNKNOWN')", name="ck_monitors_status"),
        CheckConstraint("warning_threshold_ms IS NULL OR warning_threshold_ms > 0", name="ck_monitors_warning_threshold"),
        Index("ix_monitors_due", "is_enabled", "next_check_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    check_type: Mapped[str] = mapped_column(String(10), nullable=False)
    target: Mapped[str] = mapped_column(String(500), nullable=False)
    port: Mapped[int | None] = mapped_column(Integer)
    # Si la respuesta tarda más que esto (ms) el resultado es WARNING en lugar de ONLINE.
    warning_threshold_ms: Mapped[int | None] = mapped_column(Integer)
    interval_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    current_status: Mapped[str] = mapped_column(String(10), default="UNKNOWN", nullable=False, index=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    asset: Mapped["Asset | None"] = relationship(back_populates="monitors")  # noqa: F821
    results: Mapped[list["CheckResult"]] = relationship(back_populates="monitor")


class CheckResult(Base):
    __tablename__ = "check_results"
    __table_args__ = (
        CheckConstraint("status IN ('ONLINE','OFFLINE','WARNING','UNKNOWN')", name="ck_check_results_status"),
        Index("ix_check_results_monitor_time", "monitor_id", "checked_at"),
        Index("ix_check_results_checked_at", "checked_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_time_ms: Mapped[float | None] = mapped_column()
    duration_ms: Mapped[float | None] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    monitor: Mapped[Monitor] = relationship(back_populates="results")
