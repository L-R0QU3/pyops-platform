ACTION_LABELS = {
    "login_success": "Inicio de sesión",
    "login_failed": "Intento de inicio de sesión fallido",
    "login_locked": "Correo bloqueado temporalmente por intentos fallidos",
    "logout": "Cierre de sesión",
    "profile_updated": "Perfil propio modificado",
    "demo_request_handled": "Solicitud de demo marcada como atendida",
    "demo_request_reopened": "Solicitud de demo marcada como pendiente",
    "password_changed": "Contraseña propia cambiada",
    "password_change_failed": "Intento fallido de cambio de contraseña",
    "user_created": "Usuario creado",
    "user_updated": "Usuario modificado",
    "admin_created": "Administrador creado (línea de comandos)",
    "admin_promoted": "Usuario promovido a administrador (línea de comandos)",
    "asset_created": "Activo creado",
    "asset_updated": "Activo modificado",
    "asset_archived": "Activo archivado",
    "asset_restored": "Activo restaurado",
    "monitor_created": "Monitor creado",
    "monitor_updated": "Monitor modificado",
    "monitor_archived": "Monitor archivado",
    "monitor_restored": "Monitor restaurado",
    "monitor_paused": "Monitor pausado",
    "monitor_status_changed": "Cambio de estado de un monitor",
    "automation_created": "Tarea automatizada creada",
    "automation_updated": "Tarea automatizada modificada",
    "automation_deleted": "Tarea automatizada eliminada",
    "automation_run": "Ejecución de tarea automatizada",
}


def action_label(action: str) -> str:
    return ACTION_LABELS.get(action, action)
