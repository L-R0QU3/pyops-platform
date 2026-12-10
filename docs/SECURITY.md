# Seguridad

## Implementado
- **Contraseñas:** Argon2id (argon2-cffi). Nunca se devuelven ni se registran.
- **Tokens:** JWT HS256 firmado con `SECRET_KEY` (≥32 caracteres; el valor de ejemplo se rechaza en producción), con `exp` y `jti` (identificador único) obligatorios. Vigencia por `ACCESS_TOKEN_EXPIRE_MINUTES` (60 por defecto).
- **Sesión revalidada en cada petición:** se consulta el usuario en la BD; si se desactiva o elimina, su token deja de funcionar al instante. El rol se lee de la BD, no del token.
- **Login:** mensaje de error idéntico para correo inexistente, contraseña incorrecta y usuario inactivo; se verifica un hash ficticio si el usuario no existe para no filtrar por tiempo. Longitud máxima de contraseña para evitar abuso de hashing.
- **Límite de intentos de login (FASE 7):** tras `LOGIN_MAX_FAILURES` (5) fallos de un mismo correo en `LOGIN_LOCKOUT_SECONDS` (15 min) ese correo queda bloqueado hasta que caduquen los fallos, **incluso con la contraseña correcta**; responde 429 + `Retry-After` sin verificar el hash. Se aplica igual a correos existentes e inexistentes (no revela cuentas). Un login correcto reinicia el contador. Además, tope de `LOGIN_IP_RATE_PER_MINUTE` (30) intentos por IP y minuto contra ráfagas sobre muchas cuentas. El bloqueo se audita una vez (`login_locked`); los rechazos por IP solo van al log del servidor para que una ráfaga no llene la auditoría.
- **Logout en servidor / revocación (FASE 7):** `POST /auth/logout` guarda el `jti` del token (nunca el token) en `revoked_tokens` con su expiración; desde ese momento el token da 401 en toda la API. Revoca solo esa sesión. Las filas cuyo token ya expiró se purgan en cada logout. Los tokens sin `jti` (emitidos antes de esta versión) se rechazan: hay que volver a iniciar sesión una vez tras actualizar. El frontend llama a este endpoint al pulsar «Cerrar sesión» y cierra la sesión local aunque el servidor no responda.
- **Perfil y cambio de contraseña propios (FASE 7):** pantalla «Mi perfil» (sustituye al marcador «Configuración»). Solo se puede cambiar el propio nombre; rol, correo y estado siguen siendo cosa del administrador (`extra=forbid`). Cambiar la contraseña exige la actual, aplica la misma política que el alta (≥10, mayúsculas, minúsculas y números), debe ser distinta, está limitado a 5 intentos con la actual incorrecta por usuario y 15 min, y **cierra todas las sesiones** del usuario: se fija `users.tokens_valid_after` y todo token con `iat` anterior da 401. Quien la cambió recibe un token nuevo y sigue dentro. Lo mismo ocurre cuando un administrador restablece la contraseña de otro usuario. Auditado: `profile_updated`, `password_changed`, `password_change_failed` (sin contraseñas).
- **Despliegue público (FASE 7):** `TRUSTED_PROXY_HOPS` toma la IP del cliente contando desde la DERECHA de `X-Forwarded-For` (la parte que escribe nuestro proxy); nunca la primera, que el cliente puede inventar (por eso no se usa `--forwarded-allow-ips='*'`). `POST /internal/run-due` (cron externo) exige `CRON_SECRET` ≥ 32 caracteres comparado en tiempo constante; sin secreto responde 404 y no aparece en OpenAPI. `DEMO_ACCOUNTS` impide que las cuentas públicas de demo cambien nombre o contraseña. En `ENVIRONMENT=production` se rechaza `CORS_ORIGINS='*'`. `vercel.json` añade `X-Frame-Options: DENY`, `nosniff` y `Referrer-Policy` al frontend.
- **Formulario público de demo (FASE 7):** único endpoint de escritura sin sesión. Límite de 5 solicitudes por IP y hora más un tope global de 200/hora (en memoria), campo trampa oculto para bots (se responde igual, sin guardar), `extra=forbid`, longitudes máximas y limpieza de caracteres de control. El mensaje se muestra como texto (React escapa el HTML); el correo solo se usa en un enlace `mailto:`. Solo los administradores pueden listar las solicitudes (contienen correos e IPs).
- **Permisos en backend:** dependencia `require_roles(...)`; el frontend solo oculta opciones.
- **Auditoría:** login correcto/fallido, creación y modificación de usuarios, creación de admin por CLI. Se eliminan claves sensibles (`password`, `token`…) antes de guardar.
- **Protección de autogestión:** un admin no puede desactivarse ni degradarse a sí mismo.
- CORS explícito; consultas vía ORM; secretos solo por variables de entorno.

## Decisión sobre el almacenamiento del token (frontend)
El token se guarda en `sessionStorage` (se borra al cerrar la pestaña) y se envía como Bearer. Riesgo: un XSS podría leerlo. Mitigaciones actuales: React escapa el contenido y no se usa `dangerouslySetInnerHTML`. Alternativa más robusta para una fase posterior: cookie `HttpOnly` + `SameSite` con protección CSRF.

## Pendiente (no implementado)
- Refresh tokens (la sesión dura `ACCESS_TOKEN_EXPIRE_MINUTES` y luego hay que volver a entrar).
- Un token robado sigue válido hasta que expire, se cierre con logout, se cambie la contraseña o se desactive al usuario.
- No hay «olvidé mi contraseña» (exigiría correo saliente): la restablece un administrador.
- Rate limiting general de la API (hoy: login, comprobaciones manuales y ejecuciones manuales) y cabeceras de seguridad.

## Riesgos residuales del login (FASE 7)
- **Bloqueo como denegación de servicio:** cualquiera que conozca un correo puede bloquearlo 15 min fallando 5 veces. Es temporal y queda auditado; es el precio habitual del bloqueo por cuenta.
- **Límites en memoria, por proceso:** se pierden al reiniciar el backend y con varios workers cada uno cuenta aparte (igual que los demás limitadores del proyecto). Un límite global exigiría Redis o la BD.
- **Detrás del proxy de Vite (Docker) todas las peticiones llegan con la IP del contenedor `frontend`:** el tope por IP actúa en la práctica como tope global de intentos de login por minuto. No se confía en `X-Forwarded-For` porque el puerto 8000 también está publicado y la cabecera sería falsificable. Para producción, poner un proxy inverso de confianza y leer la IP real de él.

## Monitoreo: protección SSRF (FASE 4)
Un monitor hace que EL SERVIDOR abra conexiones a un destino elegido por un usuario: es el riesgo SSRF clásico.

**Controles implementados** (código en `app/monitoring/policy.py` y `engine.py`, 91 + 37 pruebas):
1. **Quién:** solo administrador y técnico crean/editan monitores y lanzan comprobaciones. Consulta solo lee.
2. **Qué destinos:** por defecto solo IPs **públicas**. Se bloquean loopback, redes privadas (RFC 1918, ULA fc00::/7, CGNAT 100.64/10), link-local (169.254/16, fe80::/10), 0.0.0.0/8, multicast, rangos reservados y los endpoints de **metadatos cloud** (169.254.169.254, 169.254.170.2, 100.100.100.200, 168.63.129.16, fd00:ec2::254, metadata.google.internal…).
3. **Siempre bloqueados:** link-local y metadatos se bloquean **incluso con `ALLOW_PRIVATE_TARGETS=true`**. Esa variable (autorización explícita por entorno, apagada por defecto) solo habilita loopback y redes privadas.
4. **Evasiones cubiertas:** IPv4 embebida en IPv6 (`::ffff:127.0.0.1`, NAT64, 6to4, Teredo, `::a.b.c.d`), formas numéricas (`2130706433`, `0x7f.0.0.1`, `0177.0.0.1`, `127.1`), `localhost.` con punto final, nombres locales (`.local`, `.internal`, sin punto), IDN/punycode, credenciales en la URL (`user@host`, `evil.com@127.0.0.1`), barras invertidas, espacios y caracteres de control, esquemas distintos de http/https, puertos fuera de rango.
5. **DNS rebinding / TOCTOU:** el nombre se resuelve **una vez**, se validan **todas** las IPs devueltas (basta una prohibida para rechazar) y la conexión se hace **a esa IP** (el nombre solo va en `Host`/SNI; el certificado HTTPS se verifica contra el nombre). No hay segunda resolución entre validar y conectar.
6. **Redirecciones:** se siguen a mano (máx. 3) y **cada salto** repite la política completa (esquema, host, DNS, IP). Redirecciones a metadatos, IPs internas o `ftp://` se bloquean sin enviar la petición.
7. **Revalidación continua:** el destino guardado se valida otra vez en **cada** comprobación; si la política se endurece o el DNS cambia a una IP interna, el resultado es `UNKNOWN` ("bloqueado por la política") y no se contacta el destino.
8. **Límites:** tiempo total por comprobación (DNS + conexión + respuesta + redirecciones) igual al timeout del monitor (1–60 s); lectura de cuerpo máx. 64 KiB, en bruto (sin descomprimir: sin bombas de compresión); intervalo mínimo 30 s; máx. 10 comprobaciones simultáneas; máx. 200 monitores; comprobación manual con enfriamiento por monitor (10 s) y 20/min por usuario.
9. **Sin superficie extra:** solo `GET`, sin cuerpo ni cabeceras personalizadas, sin cookies, sin proxies del entorno (`trust_env=False`), verificación TLS siempre activa (no hay opción para desactivarla), **sin comandos del sistema** (por eso `ping` ICMP no se ofrece).
10. **Lista de destinos autorizados (opcional):** `MONITOR_ALLOWED_HOSTS` (host exacto, `*.dominio`, IP o CIDR). Si se define, solo esos destinos son válidos, también en redirecciones.
11. **Secretos en URLs:** la query (`?token=…`) se oculta a usuarios de solo lectura, en auditoría y en `details` del historial.

**Riesgos residuales (conocidos, no resueltos):**
- **Escaneo de puertos TCP** hacia hosts públicos: un técnico podría usar monitores TCP para sondear puertos de terceros desde el servidor. Mitigaciones: rol, tope de monitores, intervalo mínimo, límite manual y `MONITOR_ALLOWED_HOSTS`. Para un entorno compartido, usar la lista de destinos autorizados.
- **Con `ALLOW_PRIVATE_TARGETS=true`** los mensajes de error ("conexión rechazada" vs "tiempo agotado") revelan qué hay en la red interna a quien puede crear monitores. Úsalo solo en entornos confiables.
- Los límites de frecuencia son **por proceso** (memoria): con varios workers cada uno cuenta aparte.
- El resultado de una comprobación en curso puede aplicarse a un monitor cuyo destino se editó mientras tanto (ventana de segundos; sin impacto de seguridad).
- La resolución DNS depende del resolvedor del sistema; no se valida DNSSEC.
- El token del monitor en la URL sigue guardado en claro en la BD (visible a admin/técnico). No pongas secretos en URLs si puedes evitarlo.
- Docker: dentro del contenedor `127.0.0.1` es el propio contenedor; para vigilar servicios del anfitrión (`host.docker.internal`) hace falta `ALLOW_PRIVATE_TARGETS=true`.

## Eventos y alertas (FASE 5)
- Los textos de eventos y alertas los compone el servidor (nombre del monitor + mensajes del motor, nunca HTML ni contenido remoto) y la interfaz los muestra como texto: no hay inyección de HTML/JS.
- No incluyen la URL del destino ni su query string (pueden llevar tokens).
- Solo administrador y técnico cambian el estado de lectura; consulta solo puede leer (403 verificado con servidor real).
- Los filtros de fecha sin zona horaria se interpretan como UTC; `page_size` está acotado a 100.
- Riesgo residual: el mensaje de un error de ejecución por destino bloqueado menciona la IP resuelta (p. ej. «no permitida (10.0.0.5)»); es visible para todos los usuarios autenticados.

## Automatizaciones y auditoría (FASE 6)
**Controles:**
1. **Ejecución de código ajeno imposible por diseño:** catálogo cerrado de 3 operaciones propias; el contrato de la API (`extra=forbid`) rechaza cualquier campo desconocido; la configuración admite solo enteros y booleanos con rango; una prueba automática prohíbe `subprocess`, `os.system`, `eval`, `exec`, `pickle`, `importlib`… en el paquete.
2. **Mínimo privilegio:** consulta solo lee; técnico habilita/deshabilita y ejecuta; solo el administrador crea, elimina y cambia retención/frecuencia.
3. **Borrado acotado:** la limpieza va por lotes, nace deshabilitada, exige confirmación para habilitarse, y por código nunca toca alertas sin leer, usuarios, activos, monitores ni `audit_logs`.
4. **Sin fugas:** un fallo se guarda como «Error interno al ejecutar la tarea»; el detalle solo va al log del servidor.
5. **Robustez:** tiempo máximo por tipo, arrendamiento en BD (varios procesos no duplican), exclusión de ejecuciones simultáneas, límite de 10 ejecuciones manuales por minuto y usuario, tope de 20 tareas.
6. **Trazabilidad:** crear/modificar (con diff)/eliminar/ejecutar tareas quedan en la auditoría; la auditoría solo la lee el administrador y nunca contiene contraseñas ni tokens (verificado con servidor real).

**Riesgos residuales:**
- **El borrado de la limpieza es irreversible.** Mantén copias de seguridad de PostgreSQL antes de habilitarla.
- Quien puede deshabilitar la tarea de monitoreo (administrador o técnico) detiene el monitoreo automático; está confirmado en la interfaz y auditado, pero no impedido.
- La auditoría crece sin límite (no hay retención para ella).
- El límite de ejecuciones manuales es por proceso (memoria).
- La auditoría muestra correos e IP de intentos de acceso: por eso es solo para administradores.
