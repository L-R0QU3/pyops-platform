# Decisiones técnicas
1. **Gestor de paquetes frontend: pnpm** (pedido por el autor).
2. **psycopg 3** como driver (`postgresql+psycopg://`).
3. **Enums como VARCHAR + CHECK** en lugar de ENUM nativo de PostgreSQL.
4. **Eliminación lógica** (`is_archived`) en assets y monitors para conservar historial.
5. **APScheduler 3.x** (BlockingScheduler/AsyncIO en el proceso de la API) en lugar de 4.x (aún inestable); la persistencia del próximo disparo se guarda en `automation_tasks.next_run_at` / `monitors.next_check_at`.
6. **Argon2** (argon2-cffi) para hashing; **PyJWT** para tokens.
7. Versiones fijadas tal como se instalaron y probaron (ver requirements.txt / package.json).
8. **Docker opcional**: el entorno del autor no lo soporta; el flujo principal de desarrollo es PostgreSQL local + venv + pnpm.
9. **SECRET_KEY** de ejemplo (`change_me...`) rechazada si `ENVIRONMENT=production`.
10. **Login con JSON** (`{email, password}`) en vez de OAuth2 form-data, para no añadir `python-multipart`.
11. **Token en sessionStorage + Bearer** (ver SECURITY.md para el análisis de riesgo y la alternativa con cookie HttpOnly).
12. **Roles sembrados con migración de datos** (`a1b2c3d4e5f6_seed_roles`), idempotente; su downgrade no borra roles.
13. **Primer admin por CLI** (`python -m app.scripts.create_admin`) con contraseña por teclado o `PYOPS_ADMIN_PASSWORD`; no requiere variables nuevas en `.env` ni cambios en docker-compose.yml.
14. **Entrega de cambios como parche** (solo archivos nuevos/modificados), sin incluir `.env` ni `docker-compose.yml` del autor.
15. **Definición de disponibilidad:** WARNING cuenta como disponible (el servicio respondió); UNKNOWN se excluye; sin datos = `null` y la UI muestra "—". Ver docs/API.md.
16. **Dashboard con refresco automático** (TanStack Query, cada 30 s) y estado del sistema (/health) como línea secundaria; errores con botón Reintentar.
17. **Página Configuración** queda como marcador hasta la FASE 6 (no hay configuración editable definida todavía).
18. **PATCH en lugar de PUT** para editar (parcial, como en usuarios); el prompt marcaba los endpoints como orientativos.
19. **DELETE archiva** (`is_archived`) y `POST /assets/{id}/restore` revierte. Los archivados son de solo lectura hasta restaurarlos.
20. **Código de inventario en mayúsculas** para que la restricción UNIQUE de PostgreSQL no dependa de mayúsculas/minúsculas (evita una migración con índice funcional).
21. **Historial de activos = `audit_logs`** filtrado por `entity_type='asset'` (sin tabla nueva). El diff de cambios se guarda como `{campo: {from, to}}`.
22. **Errores de dominio centralizados:** `core/errors.py` (`DomainError`, `NotFoundError`, `ConflictError`) y un único manejador en `main.py`. Usuarios aún usa `HTTPException` (pendiente de unificar).
23. **Tipos de equipo de texto libre** con sugerencias (datalist) en vez de tabla de catálogo; el filtro usa los tipos realmente en uso.
24. **Planificación persistida en PostgreSQL** (`monitors.next_check_at`), no en un jobstore de APScheduler. Un único trabajo periódico (`run_due_checks`, cada `MONITOR_TICK_SECONDS`=10 s, `max_instances=1`, `coalesce`) reclama monitores vencidos con `UPDATE … FOR UPDATE SKIP LOCKED` y un **arrendamiento** (`next_check_at = ahora + timeout + 30 s`). Seguro con varios workers y tras reinicios o caídas (el arrendamiento vence y se reintenta).
25. **Motor asíncrono** (`httpx.AsyncClient` + `asyncio.open_connection`) con concurrencia acotada; la BD se usa en hilos (`asyncio.to_thread`) con sesiones propias. Los endpoints de comprobación manual son `async` para no bloquear la API.
26. **`ping` ICMP no soportado** (queda permitido por el CHECK de BD para el futuro): exigiría privilegios o ejecutar comandos del sistema, prohibido por el diseño.
27. **Semántica de estados:** 4xx = `WARNING` (el servicio responde pero el recurso falla), 5xx = `OFFLINE`, lentitud = `WARNING` según `warning_threshold_ms` (columna nueva, migración `b7c8d9e0f1a2`), política/errores internos = `UNKNOWN`.
28. **Alta de monitor acepta nombres que no resuelven** (un servicio caído debe poder monitorearse), pero rechaza los que hoy resuelven a IPs prohibidas; la comprobación revalida siempre.
29. **Pausar por activo:** al archivar un activo sus monitores activos pasan a `is_enabled=false` (auditado como `monitor_paused`, `reason=asset_archived`); restaurar el activo o un monitor **no** reactiva nada. Reactivar un monitor con el activo archivado devuelve 409.
30. **Eventos y alertas NO se generan todavía** (FASE 5). `services.monitors.record_result` ya devuelve `RecordedCheck(previous_status, new_status)` como punto de enganche.
31. **Pruebas de red sin internet:** DNS sustituible (`FakeDNS`), `httpx.MockTransport` para verificar IP fijada/cabecera Host/SNI y cada salto de redirección, servidores HTTP/TCP/TLS locales (certificado propio generado con `openssl`; si no existe, esas 2 pruebas se omiten).
32. **Transiciones puras y probadas:** `monitoring/transitions.py::classify_transition` decide evento y severidad (tabla en el docstring y en API.md); 24 pruebas cubren toda la matriz, 50 fallos seguidos = 1 evento y el "flapping".
33. **Línea base silenciosa:** el primer ONLINE de un monitor nuevo (o con destino editado) no genera evento; se reconoce porque está UNKNOWN y sin comprobaciones previas (pseudo-estado NEW). Un primer resultado con problema sí se notifica.
34. **Sin confirmación por N fallos** (debounce): se pidió explícitamente un evento en cada transición, así que un único fallo ya cambia el estado. Si hubiera falsas alarmas, la mejora natural sería exigir N fallos consecutivos (requeriría una columna nueva y migración). Anotado como idea futura.
35. **Evento, alerta, resultado y estado en la misma transacción** con `SELECT … FOR UPDATE` del monitor: es lo que impide duplicados con comprobaciones concurrentes (4 hilos → 1 evento).
36. **Leído/no leído global**, solo escribe técnico/admin (consulta no modifica, como pide el prompt). Alternativa descartada por ahora: estado por usuario (exigiría tabla nueva y migración).
37. **Sin migración en la FASE 5:** las tablas `events` y `alerts` ya existían desde la FASE 1.
38. **Auditoría de transiciones con actor sistema** (`user_id` NULL) para distinguirlas de acciones de usuarios.
39. **Notificaciones internas = insignia de no leídas** junto a «Alertas» (consulta `/alerts/unread-count` cada 30 s) y refresco automático (15 s) de las pantallas. No hay correo ni notificaciones push (el prompt lo deja para una fase posterior y no se simula).
40. **Historial global** con período por defecto de 24 h en la interfaz (Todo el historial disponible); los filtros de período se calculan relativos a «ahora» en cada petición.
41. **El monitoreo pasa a ser una tarea más** (`run_due_checks`): un único trabajo de APScheduler (`run_automations`, cada `AUTOMATION_TICK_SECONDS`=5 s) reclama tareas vencidas de `automation_tasks`. Reemplaza al ciclo propio y a `MONITOR_TICK_SECONDS`. Ventajas: se ve, se puede pausar y deja rastro. Coste: deshabilitarla detiene todo el monitoreo (la interfaz pide confirmación).
42. **Catálogo cerrado, sin comandos:** `automation/registry.py` define 3 tipos con manejadores propios. Validación estricta (claves desconocidas, tipos —un booleano no es un entero—, rangos). Una prueba impide que el paquete `app/automation` use `subprocess`, `os.system`, `eval`, `exec`, `pickle`, etc.
43. **Permisos:** todos leen; admin y técnico habilitan/deshabilitan y ejecutan; solo el administrador crea, elimina y cambia frecuencia o retención (cambiar la retención de una tarea que borra datos es una operación de administración).
44. **`automation_runs` conserva `task_name` y `task_type`** y su FK a la tarea es `SET NULL`: eliminar una tarea no borra su historial.
45. **Limpieza deshabilitada de fábrica, por lotes y con salvaguardas:** nunca toca alertas sin leer ni `audit_logs`; habilitarla exige confirmación en la interfaz y su primera ejecución espera un período completo.
46. **Ejecutor no bloqueante:** cada tick reclama (SKIP LOCKED + arrendamiento = timeout del tipo + 60 s) y lanza las tareas como `asyncio.Task` en segundo plano; una limpieza larga no frena el monitoreo. El registro «en ejecución» se libera con un `done_callback` (un `finally` no corre si la tarea se cancela antes de empezar; lo detectó una prueba).
47. **Latido del monitoreo sin historial propio:** evita ~8 600 filas diarias en `automation_runs`.
48. **Tareas predefinidas por dos vías:** la migración (instantánea) y `ensure_default_tasks` al arrancar la API (idempotente; reconoce el singleton por tipo, no por nombre), para que borrar la fila no deje el monitoreo apagado en silencio.
49. **Auditoría solo para administradores:** contiene correos e IPs de acceso. Las etiquetas en español salen del servidor (`audit_labels.py`) y las acciones del sistema se muestran con usuario nulo. Fácil de relajar si se desea.
50. **`DELETE` devuelve 204** y `apiFetch` lo admite.
51. **Bloqueo de login por correo + tope por IP** (FASE 7), reutilizando `core/ratelimit.RateLimiter` (en memoria, igual que el resto de limitadores). Por correo porque la IP no identifica al cliente detrás del proxy de Vite; el bloqueo rige aunque la contraseña sea correcta (si no, el atacante sabría cuándo acertó). Solo cuentan los fallos de credenciales, no los 422 de validación.
52. **Revocación por `jti` en una tabla** (`revoked_tokens`, migración `d9e0f1a2b3c4`) en lugar de una «versión de token» por usuario: permite cerrar una sola sesión sin expulsar al usuario de sus otros dispositivos. La lista se mantiene pequeña porque se purgan las filas cuyo token ya expiró. Coste: una consulta por clave primaria por petición autenticada.
53. **Los tokens sin `jti` se rechazan** tras actualizar: no se pueden revocar, y aceptarlos dejaría un hueco. Efecto: una sola vez, los usuarios con sesión abierta vuelven al login.
