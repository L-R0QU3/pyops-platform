# Modelo de datos (migración `ed53f8674878_initial_schema`)
- **roles** 1─N **users** (role_id).
- **assets** (inventario; `is_archived` = eliminación lógica; `inventory_code` único).
- **monitors** N─1 assets (opcional, SET NULL). Checks: `check_type`, `current_status`, intervalo ≥30 s, timeout 1–60 s. Índice `(is_enabled, next_check_at)` para localizar comprobaciones vencidas.
- **check_results** N─1 monitors (CASCADE). Índice `(monitor_id, checked_at)`.
- **events** y **alerts** referencian monitors (SET NULL); alert → event opcional. `alerts.is_read`.
- **automation_tasks**: `task_type` restringido por CHECK a tareas predefinidas (`run_due_checks`, `cleanup_old_results`, `availability_summary`).
- **audit_logs**: user_id (SET NULL), action, entity, details JSON.
Enumeraciones guardadas como VARCHAR + CHECK (no ENUM nativo) para facilitar migraciones.

## Notas de FASE 3
- `assets.inventory_code` se normaliza a mayúsculas en la aplicación; el UNIQUE de la BD es exacto. No hubo migraciones nuevas.
- El historial de un activo se consulta en `audit_logs` (`entity_type='asset'`, `entity_id=<id>`).

## Cambios de FASE 4 (migración `b7c8d9e0f1a2`)
- `monitors.warning_threshold_ms` (INTEGER NULL, CHECK > 0 si no es NULL).
- Índice `ix_check_results_checked_at` para las consultas de ventana (dashboard).
- `alembic check` confirma que modelos y migraciones coinciden.

## Cambios de FASE 6 (migración `c8d9e0f1a2b3`)
- Tabla `automation_runs` (historial): `task_id` (FK `SET NULL`), `task_name`/`task_type` (copia), `trigger` (schedule/manual), `triggered_by` (FK users `SET NULL`), `status` (OK/WARNING/ERROR), `message`, `details` JSON, `started_at`/`finished_at`/`duration_ms`. Índices por `started_at` y `(task_id, started_at)`.
- `automation_tasks`: restricción `frequency_seconds >= 5` e índice único parcial: solo una tarea `run_due_checks`.
- Datos: siembra idempotente de las 3 tareas predefinidas (limpieza deshabilitada).
