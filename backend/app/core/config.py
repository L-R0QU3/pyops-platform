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
    # Opcional: expresión regular de orígenes extra, p. ej. las vistas previas de Vercel:
    #   https://pyops-[a-z0-9-]+-tu-usuario\.vercel\.app
    cors_origin_regex: str = ""
    # Proxies de confianza delante de la API. 0 = usar la IP de la conexión (desarrollo, Docker Compose).
    # 1 = la última IP de X-Forwarded-For (la añade el proxy de Render/Railway/Nginx). Nunca se usa la primera:
    # el cliente puede inventarla.
    trusted_proxy_hops: int = 0
    # Secreto para POST /api/v1/internal/run-due (cron externo). Vacío = endpoint desactivado (404).
    cron_secret: str = ""
    # Cuentas de demostración públicas (correos separados por comas): no pueden cambiar su nombre ni su contraseña,
    # para que un visitante no deje la cuenta inutilizable para los demás.
    demo_accounts: str = ""
    # Swagger en /docs. Se puede apagar en producción con DOCS_ENABLED=false.
    docs_enabled: bool = True

    # --- Inicio de sesión (fuerza bruta) ---
    login_max_failures: int = 5  # intentos fallidos por correo antes del bloqueo temporal
    login_lockout_seconds: int = 900  # ventana/bloqueo por correo (15 min)
    login_ip_rate_per_minute: int = 30  # intentos totales por IP y minuto
    password_change_max_failures: int = 5  # contraseña actual incorrecta al cambiarla (por usuario, misma ventana)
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

    @field_validator("cron_secret")
    @classmethod
    def _cron_secret_strong(cls, v: str) -> str:
        if v and len(v) < 32:
            raise ValueError("CRON_SECRET debe tener al menos 32 caracteres (o dejarse vacío)")
        return v

    @field_validator("trusted_proxy_hops")
    @classmethod
    def _hops_range(cls, v: int) -> int:
        if not 0 <= v <= 5:
            raise ValueError("TRUSTED_PROXY_HOPS debe estar entre 0 y 5")
        return v

    @model_validator(mode="after")
    def _no_placeholder_secret_in_production(self) -> "Settings":
        if self.environment == "production" and self.secret_key.startswith("change_me"):
            raise ValueError("SECRET_KEY de ejemplo no permitida en producción")
        if self.environment == "production" and "*" in self.cors_origins_list:
            raise ValueError("CORS_ORIGINS='*' no está permitido en producción")
        return self

    @property
    def monitor_allowed_hosts_list(self) -> list[str]:
        return [h.strip().lower() for h in self.monitor_allowed_hosts.split(",") if h.strip()]

    @property
    def demo_accounts_set(self) -> set[str]:
        return {e.strip().lower() for e in self.demo_accounts.split(",") if e.strip()}

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
