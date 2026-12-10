"""Carga datos de demostración realistas (para capturas, video y la demo pública).

Uso:
    python -m app.scripts.seed_demo_data                      # contraseña aleatoria, se muestra al final
    PYOPS_DEMO_PASSWORD='DemoPyOps2026' python -m app.scripts.seed_demo_data
    python -m app.scripts.seed_demo_data --password 'DemoPyOps2026'

Seguridad:
- SOLO escribe si la base está "vacía": sin activos, monitores ni comprobaciones, y sin más usuarios que
  administradores. Si ya hay datos, no toca nada y sale con código 1. Nunca borra nada.
- Si ya existe admin@pyops.dev (p. ej. creado con create_admin), se reutiliza SIN cambiar su contraseña.
- Todo se inserta en una única transacción: o se carga completo o no se carga nada.

Qué crea: 6 usuarios, 10 activos, 7 monitores con 30 h de historial (cada 5 min), los eventos y alertas que
ese historial produce según la máquina de estados real (`classify_transition`), ejecuciones de las 3
automatizaciones (el resumen y la limpieza se ejecutan de verdad) y entradas de auditoría.
"""

import argparse
import os
import random
import secrets
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.automation.handlers import _cleanup, _summary
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    Alert, Asset, AuditLog, AutomationRun, AutomationTask, CheckResult, DemoRequest, Event, Monitor, Role, User,
)
from app.monitoring.transitions import classify_transition
from app.schemas.user import validate_password_strength
from app.services.automations import ensure_default_tasks

HISTORY_HOURS = 30
STEP_MINUTES = 5
STEPS = HISTORY_HOURS * 60 // STEP_MINUTES  # 360 comprobaciones por monitor
READ_ALERTS_OLDER_THAN = timedelta(hours=12)  # las alertas más antiguas aparecen como leídas

USERS = [
    # (correo, nombre, rol, activo)
    ("admin@pyops.dev", "Roque Administrador", "admin", True),
    ("maria.gonzalez@pyops.dev", "María González", "technician", True),
    ("carlos.munoz@pyops.dev", "Carlos Muñoz", "technician", True),
    ("ana.rojas@pyops.dev", "Ana Rojas", "viewer", True),
    ("javier.soto@pyops.dev", "Javier Soto", "viewer", True),
    ("pedro.lagos@pyops.dev", "Pedro Lagos", "viewer", False),  # cuenta desactivada (ex empleado)
]

ASSETS = [
    # código, nombre, tipo, fabricante, modelo, ip, SO, ubicación, responsable, estado, notas
    ("RT-001", "Router principal", "Router", "Cisco", "ISR 4331", "192.168.1.1", "Cisco IOS XE 17.9",
     "Sala de servidores", "María González", "active", "Salida a internet por fibra (enlace principal)."),
    ("SW-001", "Switch núcleo", "Switch", "HPE Aruba", "2930F 48G", "192.168.1.2", "ArubaOS-Switch 16.11",
     "Sala de servidores", "María González", "active", "VLAN 10 administración, VLAN 20 usuarios, VLAN 30 invitados."),
    ("SW-002", "Switch piso 2", "Switch", "TP-Link", "TL-SG3428", "192.168.1.3", None,
     "Piso 2 - Rack de comunicaciones", "Carlos Muñoz", "active", None),
    ("FW-001", "Firewall perimetral", "Firewall", "Fortinet", "FortiGate 60F", "192.168.1.254", "FortiOS 7.4",
     "Sala de servidores", "María González", "active", "Licencia UTM vigente."),
    ("SRV-001", "Servidor de aplicaciones", "Servidor", "Dell", "PowerEdge R650", "192.168.10.10",
     "Ubuntu Server 24.04 LTS", "Sala de servidores", "Carlos Muñoz", "active", "Docker: API interna y ERP."),
    ("SRV-002", "Servidor de base de datos", "Servidor", "HPE", "ProLiant DL380 Gen10", "192.168.10.11",
     "Debian 12", "Sala de servidores", "Carlos Muñoz", "in_repair", "Disco 3 del RAID degradado: reemplazo en curso."),
    ("NAS-001", "NAS de respaldos", "Almacenamiento", "Synology", "DS923+", "192.168.1.50", "DSM 7.2",
     "Sala de servidores", "Carlos Muñoz", "active", "Respaldo nocturno de SRV-001 y SRV-002."),
    ("PC-014", "PC Contabilidad 1", "PC", "Lenovo", "ThinkCentre M70q", "192.168.20.14", "Windows 11 Pro",
     "Piso 1 - Contabilidad", "Ana Rojas", "active", None),
    ("NB-022", "Notebook Gerencia", "Laptop", "Apple", "MacBook Pro 14 M3", "192.168.20.22", "macOS 15",
     "Piso 3 - Gerencia", "Javier Soto", "active", None),
    ("PC-003", "PC Recepción (antiguo)", "PC", "HP", "ProDesk 400 G4", None, "Windows 10 Pro",
     "Bodega", "Ana Rojas", "retired", "Dado de baja: reemplazado por PC-014."),
]


@dataclass
class Sample:
    status: str
    http_status: int | None = None
    rt: float | None = None
    error: str | None = None


def _ok(rng: random.Random, lo: float, hi: float, http: int | None = 200) -> Sample:
    return Sample("ONLINE", http, round(rng.uniform(lo, hi), 1))


# Cada escenario recibe (rng, i) con i = 0 (más antiguo) … STEPS-1 (ahora) y devuelve el resultado simulado.
# El estado final coincide con lo que las comprobaciones reales darán después, para que la demo sea coherente.
def sc_web(rng, i):  # caída breve de madrugada y recuperación
    if 150 <= i < 156:
        return Sample("OFFLINE", None, None, "Tiempo de espera agotado (10 s)")
    return _ok(rng, 70, 190)


def sc_api(rng, i):  # API estable con un pico de lentitud
    if 230 <= i < 242:
        return Sample("WARNING", 200, round(rng.uniform(950, 1600), 1), "Respuesta lenta: supera el umbral de 800 ms")
    return _ok(rng, 180, 420)


def sc_portal(rng, i):  # falla desde hace ~3 h y sigue caído (httpbin /status/500)
    if i >= STEPS - 36:
        return Sample("OFFLINE", 500, round(rng.uniform(120, 300), 1), "El servidor respondió HTTP 500")
    if 90 <= i < 95:
        return Sample("OFFLINE", 503, round(rng.uniform(100, 200), 1), "El servidor respondió HTTP 503")
    return _ok(rng, 150, 350)


def sc_slow(rng, i):  # servicio que responde, pero casi siempre por encima del umbral (httpbin /delay/2)
    if 40 <= i < 70 or 180 <= i < 200:
        return _ok(rng, 1200, 1450)
    return Sample("WARNING", 200, round(rng.uniform(2050, 2600), 1), "Respuesta lenta: supera el umbral de 1500 ms")


def sc_tcp(rng, i):
    return Sample("ONLINE", None, round(rng.uniform(18, 65), 1))


def sc_dns(rng, i):  # el dominio dejó de resolver hace ~1,5 h
    if i >= STEPS - 18:
        return Sample("OFFLINE", None, None, "No se pudo resolver el nombre DNS")
    return _ok(rng, 90, 240)


def sc_blocked(rng, i):  # IP privada: la política SSRF la bloquea (sin ALLOW_PRIVATE_TARGETS)
    return Sample("UNKNOWN", None, None,
                  "Destino bloqueado por la política de seguridad: dirección privada no permitida (192.168.1.50)")


MONITORS = [
    # nombre, tipo, destino, puerto, umbral_ms, código de activo, escenario
    ("Sitio web corporativo", "https", "https://www.google.com/", None, None, None, sc_web),
    ("API de pagos", "https", "https://httpbin.org/status/200", None, 800, "SRV-001", sc_api),
    ("Portal de clientes", "https", "https://httpbin.org/status/500", None, None, "SRV-001", sc_portal),
    ("API de reportes (lenta)", "https", "https://httpbin.org/delay/2", None, 1500, "SRV-001", sc_slow),
    ("GitHub (TCP 443)", "tcp", "github.com", 443, None, None, sc_tcp),
    ("Intranet antigua", "https", "https://intranet-antigua.invalid/", None, None, None, sc_dns),
    ("NAS de respaldos (red local)", "tcp", "192.168.1.50", 445, None, "NAS-001", sc_blocked),
]


DEMO_REQUESTS = [
    # nombre, correo, empresa, mensaje, horas atrás, atendida
    ("Paula Díaz", "paula.diaz@logisticasur.cl", "Logística Sur", "Somos 4 personas en TI y queremos dejar de enterarnos "
     "de las caídas por los usuarios. Tenemos unos 30 servicios web y 3 sucursales.", 50, True),
    ("Matías Fuentes", "mfuentes@colegiolosandes.cl", "Colegio Los Andes", "Necesitamos inventariar notebooks y "
     "proyectores, y monitorear la plataforma de notas. ¿Sirve para un colegio?", 20, False),
    ("Daniela Ortiz", "dortiz@clinicavalle.cl", None, "Queremos ver cómo funcionan las alertas y la auditoría "
     "antes de presentarlo a gerencia.", 3, False),
]


# --------------------------------------------------------------------------------------------------------- utilidades
def database_is_empty(db: Session) -> tuple[bool, str]:
    for model, label in ((Asset, "activos"), (Monitor, "monitores"), (CheckResult, "comprobaciones")):
        n = db.scalar(select(func.count()).select_from(model))
        if n:
            return False, f"ya hay {n} {label}"
    non_admins = db.scalar(select(func.count()).select_from(User).join(Role).where(Role.name != "admin"))
    if non_admins:
        return False, f"ya hay {non_admins} usuario(s) que no son administradores"
    return True, ""


def _password_from(args_password: str | None) -> tuple[str, bool]:
    pw = args_password or os.environ.get("PYOPS_DEMO_PASSWORD")
    if pw:
        return pw, False
    return "Demo" + secrets.token_urlsafe(9) + "7x", True  # cumple la política: mayúscula, minúscula, número, ≥10


def _audit(db: Session, when: datetime, action: str, user_id: int | None, entity: str | None = None,
           entity_id: int | None = None, details: dict | None = None) -> None:
    db.add(AuditLog(user_id=user_id, action=action, entity_type=entity,
                    entity_id=str(entity_id) if entity_id is not None else None, details=details, created_at=when))


# --------------------------------------------------------------------------------------------------------- creación
def _create_users(db: Session, password: str, now: datetime) -> tuple[dict[str, User], bool]:
    roles = {r.name: r.id for r in db.scalars(select(Role))}
    if not roles:
        raise RuntimeError("Roles no inicializados: ejecuta primero `alembic upgrade head`")
    hashed = hash_password(password)
    users: dict[str, User] = {}
    admin_reused = False
    for email, name, role, active in USERS:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:  # solo puede ser un administrador (database_is_empty lo garantiza)
            users[email] = existing
            admin_reused = True
            continue
        u = User(email=email, full_name=name, hashed_password=hashed, role_id=roles[role], is_active=active)
        db.add(u)
        db.flush()
        users[email] = u
    admin = users["admin@pyops.dev"]
    for i, (email, _, role, _) in enumerate(USERS[1:]):
        _audit(db, now - timedelta(days=20, hours=-i), "user_created", admin.id, "user", users[email].id,
               {"email": email, "role": role})
    _audit(db, now - timedelta(days=3), "user_updated", admin.id, "user", users["pedro.lagos@pyops.dev"].id,
           {"is_active": False})
    return users, admin_reused


def _create_assets(db: Session, users: dict[str, User], now: datetime) -> dict[str, Asset]:
    rng = random.Random(7)
    admin = users["admin@pyops.dev"]
    assets: dict[str, Asset] = {}
    for n, (code, name, kind, maker, model, ip, os_, loc, resp, status, notes) in enumerate(ASSETS):
        bought = date(2022, 1, 15) + timedelta(days=rng.randint(0, 900))
        a = Asset(
            inventory_code=code, name=name, asset_type=kind, manufacturer=maker, model=model,
            serial_number=f"{maker[:3].upper()}{rng.randint(10**7, 10**8 - 1)}", ip_address=ip, operating_system=os_,
            location=loc, responsible=resp, status=status, acquisition_date=bought,
            warranty_until=None if status == "retired" else bought + timedelta(days=365 * 3), notes=notes,
            created_by=admin.id,
        )
        db.add(a)
        db.flush()
        assets[code] = a
        _audit(db, now - timedelta(days=18, hours=-n), "asset_created", admin.id, "asset", a.id,
               {"inventory_code": code, "name": name})
    _audit(db, now - timedelta(days=2), "asset_updated", users["carlos.munoz@pyops.dev"].id, "asset",
           assets["SRV-002"].id, {"status": {"old": "active", "new": "in_repair"}})
    return assets


def _create_monitors_with_history(db: Session, users: dict[str, User], assets: dict[str, Asset], now: datetime) -> dict:
    tech = users["maria.gonzalez@pyops.dev"]
    start = now - timedelta(hours=HISTORY_HOURS)
    stats = {"monitors": 0, "checks": 0, "events": 0, "alerts": 0}
    for n, (name, ctype, target, port, threshold, asset_code, scenario) in enumerate(MONITORS):
        rng = random.Random(1000 + n)
        m = Monitor(
            name=name, check_type=ctype, target=target, port=port, warning_threshold_ms=threshold,
            interval_seconds=60, timeout_seconds=10, is_enabled=True, is_archived=False,
            asset_id=assets[asset_code].id if asset_code else None, created_by=tech.id,
        )
        db.add(m)
        db.flush()
        _audit(db, start - timedelta(hours=2, minutes=-n), "monitor_created", tech.id, "monitor", m.id,
               {"name": name, "check_type": ctype})
        stats["monitors"] += 1

        status, had_check, last_at = "UNKNOWN", False, None
        for i in range(STEPS):
            at = start + timedelta(minutes=STEP_MINUTES * i, seconds=rng.randint(0, 20))
            s = scenario(rng, i)
            duration = (s.rt or 0) + rng.uniform(5, 40) if s.status != "UNKNOWN" else round(rng.uniform(1, 4), 1)
            if s.status == "OFFLINE" and s.rt is None:
                duration = 10_000.0 if "Tiempo" in (s.error or "") else rng.uniform(20, 80)
            db.add(CheckResult(
                monitor_id=m.id, status=s.status, http_status=s.http_status, response_time_ms=s.rt,
                duration_ms=round(duration, 1), error_message=s.error, checked_at=at,
                details={"blocked": True} if s.status == "UNKNOWN" else None,
            ))
            stats["checks"] += 1
            t = classify_transition(status, s.status, had_check, name, s.error)
            if t is not None:
                ev = Event(monitor_id=m.id, event_type=t.event_type, previous_status=status, new_status=s.status,
                           message=t.message, created_at=at)
                db.add(ev)
                db.flush()
                db.add(Alert(monitor_id=m.id, event_id=ev.id, severity=t.severity, title=t.title,
                             description=t.message, is_read=at < now - READ_ALERTS_OLDER_THAN, created_at=at))
                _audit(db, at, "monitor_status_changed", None, "monitor", m.id,
                       {"from": status, "to": s.status, "event_type": t.event_type})
                stats["events"] += 1
                stats["alerts"] += 1
            status, had_check, last_at = s.status, True, at
        m.current_status = status
        m.last_checked_at = last_at
        m.next_check_at = now  # el planificador real toma el relevo en cuanto arranque
    return stats


def _record_run(db: Session, task: AutomationTask, when: datetime, trigger: str, by: int | None, status: str,
                message: str, details: dict | None, duration_ms: float) -> None:
    db.add(AutomationRun(
        task_id=task.id, task_name=task.name, task_type=task.task_type, trigger=trigger, triggered_by=by,
        status=status, message=message, details=details, started_at=when,
        finished_at=when + timedelta(milliseconds=duration_ms), duration_ms=duration_ms,
    ))
    if task.last_run_at is None or when > task.last_run_at:
        task.last_run_at, task.last_result, task.last_message = when, status, message
    if trigger == "manual" and by is not None:
        _audit(db, when, "automation_run", by, "automation_task", task.id, {"name": task.name, "status": status})


def _automation_runs(users: dict[str, User], now: datetime) -> int:
    """Se ejecuta DESPUÉS de confirmar el resto: el resumen y la limpieza leen la BD con su propia sesión."""
    admin, tech = users["admin@pyops.dev"].id, users["carlos.munoz@pyops.dev"].id
    with SessionLocal() as db:
        ensure_default_tasks(db)
        db.commit()
        tasks = {t.task_type: t for t in db.scalars(select(AutomationTask))}
        rng = random.Random(99)
        runs = 0

        checks = tasks["run_due_checks"]
        for k in range(6):  # ejecuciones programadas con trabajo (las vacías no dejan historial, ver DECISIONS 47)
            n = len(MONITORS)
            _record_run(db, checks, now - timedelta(minutes=5 + k * 47), "schedule", None, "OK",
                        f"Ejecutó {n} comprobación(es) de monitores", {"executed": n}, rng.uniform(900, 2600))
            runs += 1

        summary = tasks["availability_summary"]
        result = _summary(summary.config or {"window_hours": 24, "create_alert": True})  # ejecución real
        _record_run(db, summary, now - timedelta(minutes=40), "manual", admin, result.status, result.message,
                    result.details, rng.uniform(40, 120))
        _record_run(db, summary, now - timedelta(hours=24, minutes=3), "schedule", None, "OK",
                    "Disponibilidad global 99.12 % en las últimas 24 h (6 monitor(es) con datos, 1 por debajo de 99 %)",
                    {"window_hours": 24, "overall_percent": 99.12}, rng.uniform(40, 120))
        summary.next_run_at = now + timedelta(hours=23)
        runs += 2

        cleanup = tasks["cleanup_old_results"]
        cfg = cleanup.config or {"check_results_days": 90, "events_days": 365, "runs_days": 90}
        result = _cleanup(cfg, get_settings().cleanup_batch_size)  # ejecución real: con datos de 30 h no borra nada
        _record_run(db, cleanup, now - timedelta(hours=2), "manual", tech, result.status, result.message,
                    result.details, rng.uniform(15, 60))
        runs += 1
        db.commit()
    return runs


# --------------------------------------------------------------------------------------------------------- principal
def seed(password: str) -> dict:
    validate_password_strength(password)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with SessionLocal() as db:
        empty, reason = database_is_empty(db)
        if not empty:
            raise SystemExit(f"La base de datos no está vacía ({reason}). No se modificó nada.")
        users, admin_reused = _create_users(db, password, now)
        assets = _create_assets(db, users, now)
        stats = _create_monitors_with_history(db, users, assets, now)
        admin_id = users["admin@pyops.dev"].id
        for name, email, company, message, hours, handled in DEMO_REQUESTS:
            at = now - timedelta(hours=hours)
            db.add(DemoRequest(name=name, email=email, company=company, message=message, ip_address="203.0.113.10",
                               is_handled=handled, handled_by=admin_id if handled else None,
                               handled_at=at + timedelta(hours=4) if handled else None, created_at=at))
        db.commit()
    stats["runs"] = _automation_runs(users, now)
    stats.update(users=len(USERS), assets=len(ASSETS), admin_reused=admin_reused)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cargar datos de demostración en PyOps (solo con la base vacía)")
    parser.add_argument("--password", help="Contraseña para los usuarios de demo (o PYOPS_DEMO_PASSWORD)")
    args = parser.parse_args(argv)
    password, generated = _password_from(args.password)
    try:
        validate_password_strength(password)
    except ValueError as exc:
        print(f"Contraseña no válida: {exc}", file=sys.stderr)
        return 1
    try:
        stats = seed(password)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("Datos de demostración cargados:")
    print(f"  {stats['users']} usuarios, {stats['assets']} activos, {stats['monitors']} monitores")
    print(f"  {stats['checks']} comprobaciones ({HISTORY_HOURS} h), {stats['events']} eventos, "
          f"{stats['alerts']} alertas, {stats['runs']} ejecuciones de automatizaciones")
    print("\nCuentas (misma contraseña para todas):")
    for email, _, role, active in USERS:
        if email == "admin@pyops.dev" and stats["admin_reused"]:
            print(f"  {email:<28} {role:<11} (ya existía: conserva SU contraseña)")
        else:
            print(f"  {email:<28} {role:<11}{'' if active else ' (desactivada)'}")
    if generated:
        print(f"\nContraseña generada: {password}\nGuárdala ahora: no se vuelve a mostrar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
