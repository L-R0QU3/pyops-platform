"""automation runs history, safety constraints and default tasks

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
"""

import sqlalchemy as sa
from alembic import op

revision = "c8d9e0f1a2b3"
down_revision = "b7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "automation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("automation_tasks.id", ondelete="SET NULL")),
        sa.Column("task_name", sa.String(100), nullable=False),
        sa.Column("task_type", sa.String(40), nullable=False),
        sa.Column("trigger", sa.String(10), nullable=False),
        sa.Column("triggered_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text()),
        sa.Column("details", sa.JSON()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Float()),
        sa.CheckConstraint("trigger IN ('schedule','manual')", name="ck_automation_runs_trigger"),
        sa.CheckConstraint("status IN ('OK','WARNING','ERROR')", name="ck_automation_runs_status"),
    )
    op.create_index("ix_automation_runs_started", "automation_runs", ["started_at"])
    op.create_index("ix_automation_runs_task_started", "automation_runs", ["task_id", "started_at"])

    op.create_check_constraint("ck_automation_frequency", "automation_tasks", "frequency_seconds >= 5")
    op.create_index(
        "uq_automation_tasks_run_due_checks", "automation_tasks", ["task_type"], unique=True,
        postgresql_where=sa.text("task_type = 'run_due_checks'"),
    )

    # Tareas predefinidas (instantánea; en ejecución las mantiene app.services.automations.ensure_default_tasks).
    # La limpieza (destructiva) nace DESHABILITADA: hay que activarla de forma explícita.
    op.execute(
        """
        INSERT INTO automation_tasks (name, description, task_type, frequency_seconds, is_enabled, next_run_at, config)
        SELECT 'Comprobación programada de monitores',
               'Ejecuta las comprobaciones de los monitores vencidos. Si se deshabilita, el monitoreo automático se detiene.',
               'run_due_checks', 10, true, now(), '{}'::json
        WHERE NOT EXISTS (SELECT 1 FROM automation_tasks WHERE task_type = 'run_due_checks')
        """
    )
    op.execute(
        """
        INSERT INTO automation_tasks (name, description, task_type, frequency_seconds, is_enabled, next_run_at, config) VALUES
        ('Limpieza de registros antiguos',
         'Elimina comprobaciones, eventos, alertas leídas y ejecuciones de tareas anteriores a la retención configurada. Nunca borra alertas sin leer ni la auditoría.',
         'cleanup_old_results', 86400, false, now() + interval '1 day',
         '{"check_results_days": 90, "events_days": 365, "runs_days": 90}'::json),
        ('Resumen diario de disponibilidad',
         'Calcula la disponibilidad de cada monitor en la ventana configurada y publica un resumen como alerta informativa.',
         'availability_summary', 86400, true, now() + interval '1 day',
         '{"window_hours": 24, "create_alert": true}'::json)
        ON CONFLICT (name) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("uq_automation_tasks_run_due_checks", table_name="automation_tasks")
    op.drop_constraint("ck_automation_frequency", "automation_tasks", type_="check")
    op.drop_index("ix_automation_runs_task_started", table_name="automation_runs")
    op.drop_index("ix_automation_runs_started", table_name="automation_runs")
    op.drop_table("automation_runs")
