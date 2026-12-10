from dataclasses import dataclass
from typing import Awaitable, Callable, Literal


@dataclass(frozen=True)
class FieldSpec:
    """Una opción de configuración editable. La interfaz se construye a partir de esto (sin duplicar reglas)."""

    key: str
    label: str
    kind: Literal["int", "bool"]
    default: int | bool
    min: int | None = None
    max: int | None = None
    help: str = ""


@dataclass(frozen=True)
class TaskResult:
    status: str  # OK | WARNING | ERROR
    message: str
    details: dict | None = None
    idle: bool = False  # "no había nada que hacer": latido del planificador, no se registra como ejecución programada


@dataclass(frozen=True)
class TaskType:
    key: str
    label: str
    description: str
    handler: Callable[[dict], Awaitable[TaskResult]]  # código NUESTRO: el usuario solo elige entre los tipos de este catálogo
    fields: tuple[FieldSpec, ...]
    default_frequency: int
    min_frequency: int
    max_frequency: int
    timeout_seconds: int
    singleton: bool = False  # solo puede existir una (y no se elimina)
    records_scheduled_runs: bool = True  # False: el historial ya vive en otra parte (check_results)
