"""Catálogo CERRADO de tipos de tarea. Lo único que un usuario puede hacer es crear/ajustar instancias de estos tipos."""

from app.automation import handlers
from app.automation.types import FieldSpec, TaskResult, TaskType
from app.core.errors import UnprocessableError

__all__ = ["DEFAULT_TASKS", "FieldSpec", "TASK_TYPES", "TaskResult", "TaskType", "validate_config", "validate_frequency"]

TASK_TYPES: dict[str, TaskType] = {
    "run_due_checks": TaskType(
        key="run_due_checks",
        label="Comprobación programada de monitores",
        description="Ejecuta las comprobaciones de los monitores vencidos. Es la tarea que mueve todo el monitoreo automático.",
        handler=handlers.run_checks,
        fields=(),
        default_frequency=10, min_frequency=5, max_frequency=3600, timeout_seconds=300,
        singleton=True, records_scheduled_runs=False,  # su historial son los resultados de cada monitor
    ),
    "cleanup_old_results": TaskType(
        key="cleanup_old_results",
        label="Limpieza de registros antiguos",
        description="Elimina comprobaciones, eventos, alertas leídas y ejecuciones de tareas anteriores a la retención. "
                    "Nunca borra alertas sin leer ni la auditoría. Borra por lotes acotados.",
        handler=handlers.cleanup_old_results,
        fields=(
            FieldSpec("check_results_days", "Conservar resultados de comprobación (días)", "int", 90, 7, 3650),
            FieldSpec("events_days", "Conservar eventos y alertas leídas (días)", "int", 365, 30, 3650),
            FieldSpec("runs_days", "Conservar ejecuciones de tareas (días)", "int", 90, 7, 3650),
        ),
        default_frequency=86400, min_frequency=3600, max_frequency=2_592_000, timeout_seconds=600,
    ),
    "availability_summary": TaskType(
        key="availability_summary",
        label="Resumen de disponibilidad",
        description="Calcula la disponibilidad de cada monitor en la ventana indicada y publica el resumen como alerta informativa.",
        handler=handlers.availability_summary,
        fields=(
            FieldSpec("window_hours", "Ventana de análisis (horas)", "int", 24, 1, 720),
            FieldSpec("create_alert", "Publicar el resumen como alerta informativa", "bool", True),
        ),
        default_frequency=86400, min_frequency=3600, max_frequency=2_592_000, timeout_seconds=120,
    ),
}

# Tareas que deben existir. La limpieza (destructiva) nace deshabilitada: activarla es una decisión explícita.
DEFAULT_TASKS = [
    {"name": "Comprobación programada de monitores", "task_type": "run_due_checks", "is_enabled": True, "first_run_delay": False,
     "description": "Ejecuta las comprobaciones de los monitores vencidos. Si se deshabilita, el monitoreo automático se detiene."},
    {"name": "Limpieza de registros antiguos", "task_type": "cleanup_old_results", "is_enabled": False, "first_run_delay": True,
     "description": "Elimina comprobaciones, eventos, alertas leídas y ejecuciones de tareas anteriores a la retención configurada. "
                    "Nunca borra alertas sin leer ni la auditoría."},
    {"name": "Resumen diario de disponibilidad", "task_type": "availability_summary", "is_enabled": True, "first_run_delay": True,
     "description": "Calcula la disponibilidad de cada monitor en la ventana configurada y publica un resumen como alerta informativa."},
]


def default_config(spec: TaskType) -> dict:
    return {f.key: f.default for f in spec.fields}


def validate_config(spec: TaskType, raw: object) -> dict:
    """Valida contra el catálogo: solo claves conocidas, tipos estrictos y rangos. Rellena los valores por defecto."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise UnprocessableError("La configuración debe ser un objeto")
    known = {f.key: f for f in spec.fields}
    unknown = sorted(set(raw) - set(known))
    if unknown:
        raise UnprocessableError(f"Opciones de configuración no permitidas: {', '.join(map(str, unknown))}")
    out: dict = {}
    for f in spec.fields:
        value = raw.get(f.key, f.default)
        if f.kind == "bool":
            if not isinstance(value, bool):
                raise UnprocessableError(f"«{f.label}» debe ser verdadero o falso")
        else:
            if isinstance(value, bool) or not isinstance(value, int):  # bool es subclase de int: se rechaza expresamente
                raise UnprocessableError(f"«{f.label}» debe ser un número entero")
            if not (f.min <= value <= f.max):
                raise UnprocessableError(f"«{f.label}» debe estar entre {f.min} y {f.max}")
        out[f.key] = value
    return out


def validate_frequency(spec: TaskType, seconds: int) -> int:
    if not (spec.min_frequency <= seconds <= spec.max_frequency):
        raise UnprocessableError(f"La frecuencia debe estar entre {spec.min_frequency} y {spec.max_frequency} segundos")
    return seconds
