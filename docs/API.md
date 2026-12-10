# API (`/api/v1`) — documentación viva en `/docs` (Swagger) con el backend corriendo

Autenticación: `Authorization: Bearer <token>`. Errores en formato `{"detail": "..."}`.

| Método | Ruta | Acceso | Descripción |
|---|---|---|---|
| GET | `/health` | público | Estado de API y PostgreSQL |
| POST | `/auth/login` | público | Body `{email, password}` → `{access_token, token_type, expires_in, user}`. 401 con mensaje genérico si falla. **429** (con cabecera `Retry-After`) tras `LOGIN_MAX_FAILURES` fallos del mismo correo en `LOGIN_LOCKOUT_SECONDS`, o al superar `LOGIN_IP_RATE_PER_MINUTE` intentos desde una IP |
| POST | `/auth/logout` | autenticado | Revoca el token usado en la petición (204). Desde ese momento ese token responde 401 en toda la API; otras sesiones del mismo usuario siguen activas |
| POST | `/demo-requests` | **público** | Solicitud de demo desde la landing. Body `{name, email, company?, message, website?}` (`website` es una trampa para bots: si viene con valor se responde 201 sin guardar). 201 `{message}`; 422 validación; **429** tras 5 por IP/hora o 200 en total/hora |
| GET | `/demo-requests` | admin | `?handled=true\|false&page&page_size` → página con `pending` (total de pendientes) |
| PATCH | `/demo-requests/{id}` | admin | `{is_handled}`; auditado |
| GET | `/auth/me` | autenticado | Usuario actual |
| PATCH | `/auth/me` | autenticado | Perfil propio. Body `{full_name}` (2–150). Cualquier otro campo (rol, correo, estado) → 422 |
| POST | `/auth/me/password` | autenticado | Body `{current_password, new_password}` → `{access_token, token_type, expires_in, user}`. Cierra **todas** las sesiones del usuario y devuelve un token nuevo para la actual. **400** si la actual es incorrecta o la nueva es igual (no 401, para no cerrar la sesión en el frontend); **422** si la nueva no cumple la política; **429** tras 5 actuales incorrectas en 15 min |
| GET | `/dashboard/summary` | autenticado | Indicadores reales para el dashboard (ver definiciones abajo) |
| GET | `/assets` | autenticado | Listado paginado. Query: `q`, `asset_type`, `status`, `archived` (true = solo archivados), `sort` (name, inventory_code, asset_type, status, created_at), `order` (asc/desc), `page` (≥1), `page_size` (1–100, def. 20). Devuelve `{items, total, page, page_size, pages}` |
| GET | `/assets/types` | autenticado | Tipos de equipo en uso (para filtros) |
| POST | `/assets` | admin, técnico | Crea activo. 409 si el código ya existe (sin distinguir mayúsculas) |
| GET | `/assets/{id}` | autenticado | Detalle (también de archivados) |
| PATCH | `/assets/{id}` | admin, técnico | Edición parcial. 409 si está archivado o el código se repite; 400 si la garantía es anterior a la adquisición |
| DELETE | `/assets/{id}` | admin, técnico | **Archiva** (eliminación lógica, idempotente). No borra datos ni historial |
| POST | `/assets/{id}/restore` | admin, técnico | Restaura un activo archivado |
| GET | `/assets/{id}/history` | autenticado | Últimos 100 movimientos (creación, cambios con valor anterior/nuevo, archivado, restauración) con el usuario que los hizo |
| GET | `/monitors` | autenticado | Listado paginado. Query: `q` (nombre/destino), `check_type`, `status`, `enabled`, `archived`, `asset_id`, `sort` (name, check_type, current_status, last_checked_at, created_at), `order`, `page`, `page_size` |
| POST | `/monitors` | admin, técnico | Crea monitor. **422** con mensaje claro si el destino viola la política (ver SECURITY.md) |
| GET | `/monitors/{id}` | autenticado | Detalle. Usuarios de solo lectura reciben el destino sin query string |
| PATCH | `/monitors/{id}` | admin, técnico | Edición parcial. Si cambia el destino se revalida y el estado vuelve a `UNKNOWN`. 409 si está archivado o si se reactiva con el activo asociado archivado |
| DELETE | `/monitors/{id}` | admin, técnico | Archiva (conserva historial); queda pausado |
| POST | `/monitors/{id}/restore` | admin, técnico | Restaura **pausado**: hay que reactivarlo con `PATCH {is_enabled:true}` |
| POST | `/monitors/{id}/check` | admin, técnico | Comprobación inmediata. 404/409 (archivado o ya en curso)/429 (enfriamiento o límite por usuario) |
| GET | `/monitors/{id}/history` | autenticado | Resultados paginados (`page`, `page_size`, `status`), más recientes primero |
| GET | `/monitors/{id}/stats` | autenticado | Últimas 24 h: comprobaciones, disponibilidad y respuesta media |
| GET | `/events` | autenticado | Eventos de cambio de estado, recientes primero. Query: `monitor_id`, `event_type` (WENT_OFFLINE, WENT_ONLINE, WARNING_DETECTED, EXECUTION_ERROR), `since`, `until` (ISO 8601; sin zona = UTC), `page`, `page_size` (≤100) |
| GET | `/alerts` | autenticado | Alertas, recientes primero. Query: `unread` (true = no leídas, false = leídas, omitido = todas), `severity` (INFO, WARNING, CRITICAL), `monitor_id`, `page`, `page_size` |
| GET | `/alerts/unread-count` | autenticado | `{ "unread": n }` para el indicador de notificaciones |
| PATCH | `/alerts/{id}` | admin, técnico | Body `{ "is_read": bool }` (marcar leída / no leída). 404 si no existe; rechaza campos extra |
| POST | `/alerts/mark-all-read` | admin, técnico | Marca como leídas las no leídas; opcional `severity` y/o `monitor_id` para acotar. Devuelve `{ "updated": n }` (idempotente) |
| GET | `/history` | autenticado | Historial global de comprobaciones (todos los monitores). Query: `monitor_id`, `status`, `since`, `until`, `page`, `page_size` |
| GET | `/automations/types` | autenticado | Catálogo CERRADO de operaciones (con campos, rangos y valores por defecto): de aquí se construye el formulario |
| GET | `/automations` | autenticado | Tareas con estado, frecuencia, última/próxima ejecución, último resultado y configuración |
| POST | `/automations` | admin | Crea una tarea de un tipo del catálogo. 422 ante tipos, campos u opciones no permitidos; 409 nombre duplicado |
| GET | `/automations/{id}` | autenticado | Detalle |
| PATCH | `/automations/{id}` | admin / técnico | Técnico: solo `is_enabled`. Admin: además `name`, `description`, `frequency_seconds` y `config` (se fusiona y valida) |
| DELETE | `/automations/{id}` | admin | 204. 409 en la tarea de monitoreo (del sistema). El historial se conserva |
| POST | `/automations/{id}/run` | admin / técnico | Ejecución manual controlada (404 / 409 ya en curso / 429 límite 10 por minuto y usuario) |
| GET | `/automations/runs` | autenticado | Historial de ejecuciones. Query: `task_id`, `status` (OK/WARNING/ERROR), `trigger` (schedule/manual), `page`, `page_size` |
| GET | `/audit` | **admin** | Auditoría. Query: `user_id`, `system` (true = acciones del sistema), `action`, `entity_type`, `entity_id`, `since`, `until`, `page`, `page_size` |
| GET | `/audit/filters` | **admin** | Acciones (con etiqueta) y tipos de entidad presentes, para los filtros |
| GET | `/users` | admin | Lista de usuarios |
| POST | `/users` | admin | Crea usuario (`email`, `full_name`, `password`, `role`). 409 si el correo existe |
| PATCH | `/users/{id}` | admin | Cambia nombre, rol, estado o contraseña. No permite desactivarte ni quitarte el rol admin a ti mismo |

Contraseñas: mínimo 10 caracteres con mayúsculas, minúsculas y números (máx. 128).
Roles: `admin`, `technician`, `viewer` (el administrador siempre tiene acceso a todo).
Pendiente: pantalla de Configuración. monitores, eventos, alertas, automatizaciones (fases siguientes).

## Definiciones del dashboard (`/dashboard/summary`)
- **Ventana:** últimas 24 horas en cubos por hora UTC (incluye la hora actual, parcial); `availability_series` siempre trae 24 puntos.
- **Disponibilidad:** comprobaciones `ONLINE` o `WARNING` (el servicio respondió) / comprobaciones no `UNKNOWN`. `null` si no hay comprobaciones: nunca se inventa un 100 %.
- **Estados de monitores** (`monitors_online/offline/warning/unknown`): solo monitores habilitados y no archivados. `monitors` cuenta los no archivados; `monitors_disabled` los deshabilitados.
- **Incidentes:** eventos `WENT_OFFLINE`, `WARNING_DETECTED` o `EXECUTION_ERROR` en la ventana.
- `assets` excluye archivados. `checks_total` es histórico; `checks_24h` es de la ventana. Listas: 10 eventos y 10 comprobaciones recientes, hasta 50 monitores.

## Reglas de activos
- Obligatorios: `name` (2–150), `inventory_code` (se guarda en **MAYÚSCULAS** y sin espacios en los extremos), `asset_type`. Opcionales vacíos se guardan como `null`.
- `ip_address` debe ser IPv4/IPv6 válida. `status`: `active`, `in_repair`, `retired`.
- Un código de inventario archivado sigue reservado (no se puede reutilizar).
- La búsqueda trata `%` y `_` como texto literal, no como comodines.

## Reglas de monitores
- Tipos: `http`, `https` (la URL debe empezar igual), `tcp` (`target` = host o IP y `port` obligatorio). `ping` no está soportado (requeriría ICMP/privilegios o comandos del sistema).
- `interval_seconds` 30–86400 (def. 60); `timeout_seconds` 1–60 (def. 10) y ≤ intervalo; `warning_threshold_ms` opcional (> 0 y < timeout).
- Resultados: HTTP 2xx/3xx → `ONLINE`; 4xx → `WARNING`; 5xx, conexión rechazada, timeout, DNS o TLS inválido → `OFFLINE`; más lento que el umbral → `WARNING`; destino bloqueado por la política o error interno → `UNKNOWN`.
- `response_time_ms` = tiempo hasta recibir las cabeceras de la respuesta final; `duration_ms` = comprobación completa (DNS, redirecciones y lectura).
- Un monitor nuevo habilitado se programa de inmediato; al terminar cada comprobación se reprograma `intervalo` segundos después.
- **Al archivar un activo se pausan sus monitores; al restaurarlo siguen pausados** hasta que el usuario los reanude.

## Eventos y alertas (FASE 5)
Se genera **un evento solo cuando el estado de un monitor cambia** (nunca por cada comprobación repetida). Cada evento crea una alerta ligada a él:

| Transición | Evento | Severidad de la alerta |
|---|---|---|
| → OFFLINE (desde cualquier otro estado) | `WENT_OFFLINE` | CRITICAL |
| → WARNING (desde cualquier otro estado) | `WARNING_DETECTED` | WARNING |
| → ONLINE desde OFFLINE, WARNING o UNKNOWN (tras un error) | `WENT_ONLINE` | INFO |
| → UNKNOWN (error de ejecución o destino bloqueado) | `EXECUTION_ERROR` | WARNING |
| Primera comprobación ONLINE de un monitor nuevo (o con destino editado) | — (línea base, sin ruido) | — |

- Una primera comprobación que ya falla (OFFLINE, WARNING o error) sí genera evento: el estado previo es «nunca comprobado».
- Editar el destino reinicia la línea base. Pausar, reanudar, archivar o restaurar NO generan eventos.
- Evento + alerta + resultado + estado del monitor se guardan en **una sola transacción** con el monitor bloqueado: comprobaciones simultáneas no duplican eventos.
- Cada transición se audita como `monitor_status_changed` (usuario = sistema, `user_id` nulo).
- Los eventos y alertas se conservan aunque el monitor se archive.
- El estado leído/no leído es **global** (compartido por el equipo). Solo administrador y técnico pueden cambiarlo; consulta lee.

## Automatizaciones (FASE 6)
Solo existen **tres tipos**, y son código del propio sistema; el usuario únicamente crea/ajusta instancias con opciones numéricas o booleanas validadas contra el catálogo:

| Tipo | Qué hace | Frecuencia permitida | Opciones |
|---|---|---|---|
| `run_due_checks` | Ejecuta las comprobaciones de monitores vencidas (es el motor del monitoreo). **Única** y no eliminable | 5 s – 1 h (def. 10 s) | — |
| `cleanup_old_results` | Borra por lotes resultados de comprobación, eventos, alertas **leídas** y ejecuciones de tareas anteriores a la retención. Nunca borra alertas sin leer ni la auditoría | 1 h – 30 d (def. 1 d) | `check_results_days` 7–3650 (90), `events_days` 30–3650 (365), `runs_days` 7–3650 (90) |
| `availability_summary` | Calcula la disponibilidad por monitor (misma definición que el dashboard) y la publica como alerta INFO | 1 h – 30 d (def. 1 d) | `window_hours` 1–720 (24), `create_alert` (sí) |

- Tareas predefinidas (migración + arranque de la API): monitoreo (habilitada), resumen diario (habilitada), **limpieza (deshabilitada: borrar datos es una decisión explícita)**.
- Cada ejecución (programada o manual) queda en `automation_runs` con resultado `OK`/`WARNING`/`ERROR`, mensaje, detalle y duración, y se audita como `automation_run` (usuario = quien la lanzó, o sistema). La tarea de monitoreo **no** genera una fila por ciclo (su historial son los resultados de cada monitor): solo actualiza «última ejecución» (latido) y, si hubo trabajo, el último mensaje.
- Un error del manejador se registra como `ERROR` con el mensaje genérico «Error interno al ejecutar la tarea» (el detalle va solo al log del servidor). Cada tipo tiene un tiempo máximo.
- La limpieza actúa por lotes (máx. 50 000 filas por tabla y ejecución): si queda más, continúa en la siguiente.

## Auditoría (FASE 6)
Registra login (correcto y fallido, con IP), usuarios, activos, monitores (incluido pausado por activo archivado), cambios de estado de monitores (usuario = sistema), y las tareas (crear, modificar con diff, eliminar, ejecutar). Los valores sensibles (`password`, `token`…) se eliminan antes de guardar. Solo la ven los administradores.
