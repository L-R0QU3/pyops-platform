#!/usr/bin/env python3
"""Genera el material visual de PyOps: 8 capturas (4 claras, 4 oscuras) y un video de ~1 minuto.

Requisitos: la app levantada (docker compose up -d) con datos de demo cargados
(python -m app.scripts.seed_demo_data) y Playwright instalado (ver la sección «Capturas y video» del README).

Uso (desde la raíz del proyecto, en WSL):
    export PYOPS_PASSWORD='DemoPyOps2026'          # contraseña del admin (o la pide por teclado)
    python scripts/capture_media.py                 # capturas + video
    python scripts/capture_media.py --only shots    # solo capturas
    python scripts/capture_media.py --only video    # solo video
    python scripts/capture_media.py --hidpi         # capturas al doble de resolución (más nítidas, más pesadas)

Salida:
    docs/screenshots/01-dashboard-claro.png … 08-perfil-oscuro.png
    docs/video/pyops-demo.mp4    (si ffmpeg está instalado; si no, docs/video/pyops-demo.webm)

El video crea un activo real ("Punto de acceso Wi-Fi …") con un código único en cada ejecución.
"""

from __future__ import annotations

import argparse
import getpass
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Browser, BrowserContext, Page, TimeoutError as PWTimeout, expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS_DIR = ROOT / "docs" / "screenshots"
VIDEO_DIR = ROOT / "docs" / "video"
VIEWPORT = {"width": 1440, "height": 900}
VIDEO_SIZE = {"width": 1280, "height": 720}

# Cursor visible en el video (Playwright no graba el puntero del sistema).
CURSOR_JS = """
(() => {
  if (window.__pyopsCursor) return; window.__pyopsCursor = true;
  const add = () => {
    const c = document.createElement('div');
    c.id = '__cursor';
    Object.assign(c.style, {position:'fixed', zIndex: 2147483647, width:'18px', height:'18px', marginLeft:'-9px',
      marginTop:'-9px', borderRadius:'50%', background:'rgba(47,91,234,.35)', border:'2px solid #2f5bea',
      pointerEvents:'none', transition:'transform .12s ease, background .12s ease', left:'-40px', top:'-40px'});
    document.body.appendChild(c);
    addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', () => { c.style.transform = 'scale(.7)'; c.style.background = 'rgba(47,91,234,.6)'; }, true);
    addEventListener('mouseup', () => { c.style.transform = ''; c.style.background = 'rgba(47,91,234,.35)'; }, true);
  };
  document.readyState === 'loading' ? addEventListener('DOMContentLoaded', add) : add();
})();
"""


# ------------------------------------------------------------------------------------------------------- utilidades
def log(msg: str) -> None:
    print(f"  {msg}", flush=True)


def new_context(browser: Browser, theme: str, *, scale: float = 1, video: bool = False) -> BrowserContext:
    opts: dict = {"viewport": VIDEO_SIZE if video else VIEWPORT, "device_scale_factor": scale, "locale": "es-CL",
                  "timezone_id": "America/Santiago", "reduced_motion": "no-preference"}
    if video:
        opts["record_video_dir"] = str(VIDEO_DIR / ".tmp")
        opts["record_video_size"] = VIDEO_SIZE
    ctx = browser.new_context(**opts)
    # El tema se fija antes de que cargue la app (el script de index.html lo aplica sin destello).
    ctx.add_init_script(f"try {{ localStorage.setItem('pyops.theme', '{theme}') }} catch (e) {{}}")
    if video:
        ctx.add_init_script(CURSOR_JS)
    ctx.set_default_timeout(15_000)
    return ctx


def settle(page: Page, ms: int = 1200) -> None:
    """Espera a que no haya peticiones pendientes y deja terminar las animaciones (gráficos de Recharts)."""
    try:
        page.wait_for_load_state("networkidle", timeout=8_000)
    except PWTimeout:
        pass  # la app consulta periódicamente; no es un error
    page.wait_for_timeout(ms)


def login(page: Page, base: str, email: str, password: str, *, slow: bool = False) -> None:
    """Entra por el diálogo de la landing (igual que una persona)."""
    page.goto(f"{base}/login")
    page.get_by_role("button", name="Iniciar sesión").first.click()
    dialog = page.get_by_role("dialog", name="Iniciar sesión")
    if slow:  # escritura visible para el video
        dialog.get_by_label("Correo").press_sequentially(email, delay=45)
        dialog.get_by_label("Contraseña").press_sequentially(password, delay=45)
    else:
        dialog.get_by_label("Correo").fill(email)
        dialog.get_by_label("Contraseña").fill(password)
    dialog.get_by_role("button", name="Ingresar").click()
    try:
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible(timeout=15_000)
    except AssertionError:
        alert = page.get_by_role("alert")
        reason = alert.inner_text() if alert.count() else "sin mensaje"
        sys.exit(f"No se pudo iniciar sesión con {email}: {reason}")


def move_and_click(page: Page, locator, pause: int = 350) -> None:
    """Mueve el cursor visible hasta el elemento antes de hacer clic (se nota en el video)."""
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    if box:
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=18)
        page.wait_for_timeout(pause)
    locator.click()


def smooth_scroll(page: Page, to_y: int, duration_ms: int = 1200) -> None:
    page.evaluate(
        """([y, d]) => new Promise(r => { const s = scrollY, t0 = performance.now();
            const f = t => { const k = Math.min(1, (t - t0) / d), e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2;
              scrollTo(0, s + (y - s) * e); k < 1 ? requestAnimationFrame(f) : r(); }; requestAnimationFrame(f); })""",
        [to_y, duration_ms],
    )


# ------------------------------------------------------------------------------------------------------- capturas
def take_screenshots(browser: Browser, base: str, email: str, password: str, scale: float) -> list[Path]:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    def shot(page: Page, name: str, full_page: bool = False) -> None:
        path = SHOTS_DIR / name
        page.screenshot(path=str(path), full_page=full_page)
        saved.append(path)
        log(f"✓ {path.relative_to(ROOT)}")

    print("Capturas en modo claro")
    ctx = new_context(browser, "light", scale=scale)
    page = ctx.new_page()
    login(page, base, email, password)
    expect(page.get_by_label("Gráfico de disponibilidad por hora")).to_be_visible()
    settle(page, 1800)
    shot(page, "01-dashboard-claro.png")

    page.goto(f"{base}/assets")
    expect(page.get_by_role("table")).to_be_visible()
    settle(page)
    shot(page, "02-activos-claro.png")

    page.goto(f"{base}/monitors")
    expect(page.get_by_role("table")).to_be_visible()
    settle(page)
    shot(page, "03-monitoreo-claro.png")

    page.goto(f"{base}/alerts")
    expect(page.get_by_role("heading", name="Alertas")).to_be_visible()
    settle(page)
    shot(page, "04-alertas-claro.png")
    ctx.close()

    print("Capturas en modo oscuro")
    ctx = new_context(browser, "dark", scale=scale)
    page = ctx.new_page()
    login(page, base, email, password)
    page.goto(f"{base}/monitors")
    expect(page.get_by_role("table")).to_be_visible()
    # Preferimos el monitor del sitio web (gráfico con buena forma); si no existe, el primero de la lista.
    target = page.get_by_role("link", name="Sitio web corporativo")
    (target if target.count() else page.get_by_role("table").get_by_role("link").first).click()
    expect(page.get_by_label("Gráfico de tiempo de respuesta")).to_be_visible()
    settle(page, 1800)
    shot(page, "05-detalle-monitor-oscuro.png")

    page.goto(f"{base}/events")
    expect(page.get_by_role("heading", name="Eventos")).to_be_visible()
    settle(page)
    shot(page, "06-eventos-oscuro.png")

    page.goto(f"{base}/automations")
    expect(page.get_by_role("heading", name="Automatizaciones")).to_be_visible()
    settle(page)
    shot(page, "07-automatizaciones-oscuro.png")

    page.goto(f"{base}/profile")
    expect(page.get_by_role("heading", name="Mi perfil")).to_be_visible()
    settle(page, 600)
    shot(page, "08-perfil-oscuro.png")
    ctx.close()
    return saved


# ----------------------------------------------------------------------------------------------------------- video
def record_video(browser: Browser, base: str, email: str, password: str, want_mp4: bool) -> list[Path]:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = VIDEO_DIR / ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    print("Grabando video (~1 minuto)")
    ctx = new_context(browser, "light", video=True)
    page = ctx.new_page()
    started = time.monotonic()
    try:
        _walkthrough(page, base, email, password, started)
    except Exception as exc:  # el video se guarda igual: mejor un video corto que ninguno
        log(f"⚠ el recorrido se detuvo antes de tiempo: {str(exc).splitlines()[0]}")
    return _save_video(page, ctx, tmp, started, want_mp4)


def _walkthrough(page: Page, base: str, email: str, password: str, started: float) -> None:

    # 1) Landing: el tablero se anima al cargar; recorrido por las funciones.
    page.goto(f"{base}/login")
    page.wait_for_timeout(3500)
    smooth_scroll(page, 760, 1600)
    page.wait_for_timeout(2200)
    smooth_scroll(page, 0, 1200)
    page.wait_for_timeout(500)
    log("landing")

    # 2) Inicio de sesión (escritura visible).
    move_and_click(page, page.get_by_role("button", name="Iniciar sesión").first)
    dialog = page.get_by_role("dialog", name="Iniciar sesión")
    dialog.get_by_label("Correo").press_sequentially(email, delay=45)
    dialog.get_by_label("Contraseña").press_sequentially(password, delay=45)
    page.wait_for_timeout(300)
    move_and_click(page, dialog.get_by_role("button", name="Ingresar"))
    try:
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    except AssertionError:
        sys.exit(f"No se pudo iniciar sesión con {email} durante la grabación")
    log("login")

    # 3) Dashboard: recorrer indicadores y el gráfico (tooltip al pasar el cursor).
    page.wait_for_timeout(2200)
    chart = page.get_by_label("Gráfico de disponibilidad por hora")
    box = chart.bounding_box()
    if box:
        for frac in (0.2, 0.45, 0.7, 0.92):
            page.mouse.move(box["x"] + box["width"] * frac, box["y"] + box["height"] * 0.5, steps=20)
            page.wait_for_timeout(650)
    smooth_scroll(page, 520, 1200)
    page.wait_for_timeout(1800)
    smooth_scroll(page, 0, 800)
    log("dashboard")

    # 4) Crear un activo.
    move_and_click(page, page.get_by_role("link", name="Activos TI"))
    expect(page.get_by_role("table")).to_be_visible()
    page.wait_for_timeout(1200)
    move_and_click(page, page.get_by_role("button", name="Nuevo activo"))
    form = page.get_by_role("dialog", name="Nuevo activo")
    code = f"AP-{time.strftime('%H%M%S')}"
    form.get_by_label("Nombre", exact=True).press_sequentially("Punto de acceso Wi-Fi piso 3", delay=30)
    form.get_by_label("Código de inventario").press_sequentially(code, delay=40)
    form.get_by_label("Tipo de equipo").press_sequentially("Access Point", delay=30)
    form.get_by_label("Fabricante").press_sequentially("Ubiquiti", delay=30)
    form.get_by_label("Modelo").press_sequentially("UniFi U6 Pro", delay=30)
    form.get_by_label("Dirección IP").press_sequentially("192.168.30.15", delay=30)
    form.get_by_label("Ubicación").press_sequentially("Piso 3 - Pasillo", delay=25)
    page.wait_for_timeout(400)
    move_and_click(page, form.get_by_role("button", name="Guardar"))
    expect(page.get_by_role("link", name="Punto de acceso Wi-Fi piso 3").first).to_be_visible()
    page.wait_for_timeout(2000)
    log(f"activo creado ({code})")

    # 5) Ver una alerta crítica y saltar al monitor afectado.
    move_and_click(page, page.get_by_role("link", name="Alertas").first)
    expect(page.get_by_role("heading", name="Alertas")).to_be_visible()
    page.wait_for_timeout(1800)
    # Una alerta crítica (el badge es un <span>; el filtro «Severidad» tiene un <option> igual). Se prefiere la del
    # portal: su monitor tiene tiempos de respuesta y el gráfico se ve; un fallo de DNS no tiene gráfico.
    critical = page.locator("li").filter(has=page.locator('span:text-is("CRITICAL")'))
    preferred = critical.filter(has_text="Portal de clientes")
    card = (preferred if preferred.count() else critical).first
    if card.count():
        card.scroll_into_view_if_needed()
        box = card.bounding_box()
        if box:
            page.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + 24, steps=20)
        page.wait_for_timeout(1800)
        see_monitor = card.get_by_role("link", name="Ver monitor")
    else:
        see_monitor = page.get_by_role("link", name="Ver monitor").first
    if see_monitor.count():
        move_and_click(page, see_monitor)
        # La página del monitor siempre tiene su historial; el gráfico solo si hay tiempos de respuesta.
        expect(page.get_by_role("heading", name="Historial de comprobaciones")).to_be_visible()
        page.wait_for_timeout(1500)
        smooth_scroll(page, 450, 1200)
        page.wait_for_timeout(1500)
    log("alerta")

    # Completar hasta ~60 s con un cierre estable.
    remaining = 60 - (time.monotonic() - started)
    if remaining > 0:
        page.wait_for_timeout(min(remaining, 12) * 1000)



def _save_video(page: Page, ctx: BrowserContext, tmp: Path, started: float, want_mp4: bool) -> list[Path]:
    video = page.video
    ctx.close()  # el archivo se escribe al cerrar el contexto
    out = VIDEO_DIR / "pyops-demo.webm"
    Path(video.path()).replace(out)
    shutil.rmtree(tmp, ignore_errors=True)
    saved = [out]
    log(f"✓ {out.relative_to(ROOT)} ({time.monotonic() - started:.0f} s)")

    if want_mp4:
        if shutil.which("ffmpeg"):
            mp4 = VIDEO_DIR / "pyops-demo.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
                check=True,
            )
            out.unlink()  # el .mp4 basta: pesa menos y GitHub lo reproduce en el navegador
            saved = [mp4]
            log(f"✓ {mp4.relative_to(ROOT)} (convertido; se eliminó el .webm)")
        else:
            log("ffmpeg no está instalado: se omitió el .mp4 (sudo apt install ffmpeg)")
    return saved


# ------------------------------------------------------------------------------------------------------- principal
def main() -> int:
    ap = argparse.ArgumentParser(description="Capturas y video de PyOps con Playwright")
    ap.add_argument("--base-url", default=os.environ.get("PYOPS_URL", "http://localhost:5173"))
    ap.add_argument("--email", default=os.environ.get("PYOPS_EMAIL", "admin@pyops.dev"))
    ap.add_argument("--only", choices=["shots", "video"], help="generar solo capturas o solo video")
    ap.add_argument("--hidpi", action="store_true", help="capturas a 2x (pantallas retina)")
    ap.add_argument("--no-mp4", action="store_true", help="no convertir el video a .mp4")
    ap.add_argument("--headed", action="store_true", help="mostrar el navegador mientras trabaja")
    args = ap.parse_args()

    password = os.environ.get("PYOPS_PASSWORD") or getpass.getpass(f"Contraseña de {args.email}: ")
    base = args.base_url.rstrip("/")

    with sync_playwright() as p:
        # PYOPS_CHROME: ruta opcional a un Chrome/Chromium ya instalado (si no, el de Playwright).
        browser = p.chromium.launch(headless=not args.headed, executable_path=os.environ.get("PYOPS_CHROME") or None)
        try:
            # Comprobación previa: que la app responda.
            probe = browser.new_page()
            try:
                probe.goto(f"{base}/login", timeout=10_000)
            except Exception:
                sys.exit(f"No se pudo abrir {base}. ¿Está levantado el proyecto? (docker compose up -d)")
            probe.close()

            files: list[Path] = []
            if args.only in (None, "shots"):
                files += take_screenshots(browser, base, args.email, password, 2 if args.hidpi else 1)
            if args.only in (None, "video"):
                files += record_video(browser, base, args.email, password, not args.no_mp4)
        finally:
            browser.close()

    print(f"\nListo: {len(files)} archivo(s) en docs/screenshots y docs/video")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
