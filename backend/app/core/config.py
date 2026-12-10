from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración cargada desde variables de entorno / archivo .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "PyOps"
    environment: str = "development"  # development | production | test
    database_url: str
    secret_key: str
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"

    # --- Inicio de sesión (fuerza bruta) ---
    login_max_failures: int = 5  # intentos fallidos por correo antes del bloqueo temporal
    login_lockout_seconds: int = 900  # ventana/bloqueo por correo (15 min)
    login_ip_rate_per_minute: int = 30  # intentos totales por IP y minuto
    # Si es True se permite monitorear destinos privados/loopback (solo desarrollo).
    allow_private_targets: bool = False
    scheduler_enabled: bool = True

    # --- Monitoreo (todos tienen valores por defecto; no hace falta tocar el .env) ---
    # Lista separada por comas de destinos permitidos (host, *.dominio, IP o CIDR). Vacía = sin restricción extra.
    monitor_allowed_hosts: str = ""
    monitor_batch_size: int = 20  # máximo de monitores reclamados por tick
    monitor_max_concurrency: int = 10  # comprobaciones simultáneas
    monitor_max_redirects: int = 3
    monitor_max_body_bytes: int = 65536  # tope de lectura del cuerpo de respuesta
    max_monitors: int = 200
    manual_check_cooldown_seconds: int = 10  # mínimo entre dos comprobaciones del mismo monitor
    manual_check_rate_per_minute: int = 20  # por usuario

    # --- Automatizaciones ---
    automation_tick_seconds: int = 5  # cada cuánto busca tareas vencidas el planificador
    max_automation_tasks: int = 20
    automation_run_rate_per_minute: int = 10  # ejecuciones manuales por usuario
    cleanup_batch_size: int = 50_000  # filas máximas por tabla en cada ejecución de limpieza

    @field_validator("secret_key")
    @classmethod
    def _secret_not_trivial(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY debe tener al menos 32 caracteres")
        return v

    @model_validator(mode="after")
    def _no_placeholder_secret_in_production(self) -> "Settings":
        if self.environment == "production" and self.secret_key.startswith("change_me"):
            raise ValueError("SECRET_KEY de ejemplo no permitida en producción")
        return self

    @property
    def monitor_allowed_hosts_list(self) -> list[str]:
        return [h.strip().lower() for h in self.monitor_allowed_hosts.split(",") if h.strip()]

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
