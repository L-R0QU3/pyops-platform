# Roadmap
- [x] FASE 0 Inspección y planificación
- [x] FASE 1 Fundamentos (Docker sin probar)
- [x] FASE 2 Autenticación, roles y dashboard (login, JWT, roles, usuarios API+UI, dashboard con datos reales)
- [x] FASE 3 Activos TI (CRUD, búsqueda, filtros, paginación, archivado, historial)
- [x] FASE 4 Monitoreo + SSRF (CRUD, motor HTTP/HTTPS/TCP, planificador en segundo plano, historial, protección SSRF)
- [x] FASE 5 Eventos y alertas (transiciones de estado, alertas INFO/WARNING/CRITICAL, historial global, notificaciones internas)
- [x] FASE 6 Automatizaciones y auditoría (tareas predefinidas seguras, historial de ejecuciones, pantalla de Auditoría)
- [ ] FASE 7 Calidad, seguridad pendiente y documentación final
  - [x] Límite de intentos de login (bloqueo temporal por correo + tope por IP)
  - [x] Logout en servidor: revocación de tokens por `jti`
  - [ ] Pantalla «Configuración»: implementar o retirar del menú
  - [ ] Revisión responsive (tablas y menú en móvil)
  - [ ] Documentación final (README, ARCHITECTURE, SECURITY, ROADMAP)
  - [ ] Verificación de los 18 criterios de aceptación

## Ideas futuras (no son MVP)
- **Exigir 3 fallos consecutivos antes de pasar a OFFLINE y alertar** (acordado con el autor como mejora si aparecen falsas alarmas). Requiere una columna (contador) en `monitors` y migración; hoy un solo fallo ya cambia el estado, como pide el Prompt Maestro.
- Estado leído/no leído **por usuario** (tabla `alert_reads`).
- Notificaciones por correo (hoy solo internas).
- Cookie `HttpOnly` + CSRF en lugar de `sessionStorage`; cambio de la propia contraseña (que además revoque las demás sesiones); refresh tokens.
- Retención configurable también para la auditoría (hoy nunca se limpia).
- Comprobación ICMP (`ping`) solo si se resuelve sin comandos del sistema ni privilegios.
