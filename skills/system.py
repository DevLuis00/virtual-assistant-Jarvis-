import subprocess
import psutil
import platform
import socket
import shutil
import os
from datetime import datetime

# ── Mapa de aplicaciones ───────────────────────────────────────────────────────
APP_MAP = {
    # Navegadores
    "firefox":      {"cmd": ["firefox"]},
    "chrome":       {"cmd": ["google-chrome-stable", "google-chrome"]},
    "chromium":     {"cmd": ["chromium-browser", "chromium"]},
    "brave":        {"cmd": ["brave-browser", "brave"]},
    # Desarrollo
    "vscode":       {"cmd": ["code"]},
    "code":         {"cmd": ["code"]},
    "terminal":     {"cmd": ["gnome-terminal", "konsole", "xfce4-terminal", "xterm"]},
    # Archivos
    "nautilus":     {"cmd": ["nautilus"]},
    "files":        {"cmd": ["nautilus", "thunar", "dolphin"]},
    "thunar":       {"cmd": ["thunar"]},
    "dolphin":      {"cmd": ["dolphin"]},
    # Media
    "vlc":          {"cmd": ["vlc"]},
    "spotify":      {"cmd": ["spotify"], "flatpak": "com.spotify.Client", "snap": "spotify"},
    "gimp":         {"cmd": ["gimp"]},
    "obs":          {"cmd": ["obs"]},
    # Comunicación
    "discord":      {"cmd": ["discord"], "flatpak": "com.discordapp.Discord"},
    "telegram":     {"cmd": ["telegram-desktop"], "flatpak": "org.telegram.desktop"},
    "slack":        {"cmd": ["slack"], "flatpak": "com.slack.Slack", "snap": "slack"},
    # Oficina
    "libreoffice":  {"cmd": ["libreoffice"]},
    "writer":       {"cmd": ["libreoffice", "--writer"]},
    "calc":         {"cmd": ["libreoffice", "--calc"]},
    "impress":      {"cmd": ["libreoffice", "--impress"]},
    "gedit":        {"cmd": ["gedit"]},
    "kate":         {"cmd": ["kate"]},
    # Utilidades
    "calculator":   {"cmd": ["gnome-calculator", "kcalc"]},
    "calculadora":  {"cmd": ["gnome-calculator", "kcalc"]},
    "settings":     {"cmd": ["gnome-control-center", "systemsettings"]},
    "configuración":{"cmd": ["gnome-control-center", "systemsettings"]},
    # Juegos
    "steam":        {"cmd": ["steam"]},
}

# Nombres de procesos conocidos para cerrarlos
PROCESS_NAMES = {
    "firefox":     ["firefox", "firefox-esr"],
    "chrome":      ["google-chrome", "chrome"],
    "chromium":    ["chromium", "chromium-browser"],
    "brave":       ["brave"],
    "vscode":      ["code"],
    "code":        ["code"],
    "vlc":         ["vlc"],
    "spotify":     ["spotify"],
    "gimp":        ["gimp"],
    "obs":         ["obs"],
    "discord":     ["Discord", "discord"],
    "telegram":    ["telegram-desktop", "telegram-deskto"],
    "libreoffice": ["soffice"],
    "nautilus":    ["nautilus"],
    "thunar":      ["thunar"],
    "steam":       ["steam"],
    "gedit":       ["gedit"],
    "kate":        ["kate"],
    "terminal":    ["gnome-terminal-server", "konsole", "xfce4-terminal"],
}


def open_app(name: str) -> dict:
    """Abre una aplicación por nombre. Soporta binarios, flatpak y snap."""
    key = name.lower().strip()
    entry = APP_MAP.get(key)

    if not entry:
        # Intentar abrir directamente
        try:
            subprocess.Popen([key], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"{name} abierto correctamente"}
        except FileNotFoundError:
            return {"status": "error", "message": f"No se encontró la aplicación '{name}'"}

    cmds = entry.get("cmd", [])

    # Si tiene múltiples args (ej: libreoffice --writer)
    if len(cmds) > 1 and cmds[0] in ("libreoffice",):
        try:
            subprocess.Popen(cmds, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"{name} abierto correctamente"}
        except FileNotFoundError:
            pass

    # Intentar cada binario
    for cmd in cmds:
        try:
            subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"{name} abierto correctamente"}
        except FileNotFoundError:
            continue

    # Intentar flatpak
    flatpak_id = entry.get("flatpak")
    if flatpak_id:
        try:
            subprocess.Popen(["flatpak", "run", flatpak_id],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"{name} abierto (flatpak)"}
        except FileNotFoundError:
            pass

    # Intentar snap
    snap_name = entry.get("snap")
    if snap_name:
        try:
            subprocess.Popen(["snap", "run", snap_name],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"{name} abierto (snap)"}
        except FileNotFoundError:
            pass

    return {"status": "error", "message": f"No se encontró la aplicación '{name}'"}


def close_app(name: str) -> dict:
    """Cierra una aplicación por nombre."""
    key = name.lower().strip()
    procs = PROCESS_NAMES.get(key, [key])

    killed = False
    for pname in procs:
        try:
            result = subprocess.run(["pkill", "-f", pname],
                                    capture_output=True, timeout=5)
            if result.returncode == 0:
                killed = True
        except Exception:
            continue

    # También intentar wmctrl si está disponible
    if not killed and shutil.which("wmctrl"):
        try:
            out = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True, timeout=3)
            for line in out.stdout.split("\n"):
                if key in line.lower():
                    wid = line.split()[0]
                    subprocess.run(["wmctrl", "-i", "-c", wid], timeout=3)
                    killed = True
        except Exception:
            pass

    if killed:
        return {"status": "ok", "message": f"{name} cerrado"}
    return {"status": "error", "message": f"No se encontró '{name}' en ejecución"}


def search_web(query: str, browser: str = "") -> dict:
    """Abre el navegador con una búsqueda en Google."""
    import urllib.parse
    url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"

    if browser:
        entry = APP_MAP.get(browser.lower())
        if entry:
            for cmd in entry.get("cmd", []):
                try:
                    subprocess.Popen([cmd, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"status": "ok", "message": f"Buscando '{query}' en {browser}"}
                except FileNotFoundError:
                    continue

    try:
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": f"Buscando '{query}' en el navegador"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def open_url(url: str, browser: str = "") -> dict:
    """Abre una URL en el navegador."""
    if browser:
        entry = APP_MAP.get(browser.lower())
        if entry:
            for cmd in entry.get("cmd", []):
                try:
                    subprocess.Popen([cmd, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"status": "ok", "message": f"Abriendo {url} en {browser}"}
                except FileNotFoundError:
                    continue

    try:
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": f"Abriendo {url}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def get_system_info() -> dict:
    try:
        cpu    = psutil.cpu_percent(interval=1)
        ram    = psutil.virtual_memory()
        disk   = psutil.disk_usage("/")
        uptime = datetime.now() - datetime.fromtimestamp(psutil.boot_time())
        h, r   = divmod(int(uptime.total_seconds()), 3600)
        return {
            "status":       "ok",
            "cpu_percent":  cpu,
            "ram_used_gb":  round(ram.used  / 1e9, 1),
            "ram_total_gb": round(ram.total / 1e9, 1),
            "ram_percent":  ram.percent,
            "disk_used_gb": round(disk.used  / 1e9, 1),
            "disk_total_gb":round(disk.total / 1e9, 1),
            "disk_percent": disk.percent,
            "uptime":       f"{h}h {r//60}m",
            "hostname":     platform.node(),
            "os":           platform.system(),
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def get_datetime() -> dict:
    now = datetime.now()
    return {
        "status": "ok",
        "date":   now.strftime("%A, %d de %B de %Y"),
        "time":   now.strftime("%H:%M:%S"),
    }


def get_network_info() -> dict:
    """Obtiene información de red: IP local, IP pública, conectividad."""
    info = {"status": "ok"}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        info["ip_local"] = s.getsockname()[0]
        s.close()
    except Exception:
        info["ip_local"] = "No disponible"

    try:
        import requests
        r = requests.get("https://api.ipify.org?format=json", timeout=4)
        info["ip_publica"] = r.json().get("ip", "No disponible")
        info["conectado"]  = True
    except Exception:
        info["ip_publica"] = "No disponible"
        info["conectado"]  = False

    return info


def take_screenshot(filename: str = "") -> dict:
    """Captura de pantalla."""
    if not filename:
        filename = f"/tmp/jarvis_screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"

    for cmd in [
        ["gnome-screenshot", "-f", filename],
        ["scrot", filename],
        ["import", "-window", "root", filename],
    ]:
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, check=True, timeout=5)
                return {"status": "ok", "message": f"Captura guardada en {filename}", "file": filename}
            except Exception:
                continue
    return {"status": "error", "message": "No se encontró herramienta de captura. Instala gnome-screenshot o scrot."}


def set_brightness(level: int) -> dict:
    """Ajusta brillo de pantalla (0-100)."""
    level = max(0, min(100, level))
    if shutil.which("brightnessctl"):
        try:
            subprocess.run(["brightnessctl", "set", f"{level}%"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"Brillo ajustado a {level}%"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    if shutil.which("xrandr"):
        try:
            out = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True)
            lines = out.stdout.strip().split("\n")
            if len(lines) > 1:
                monitor = lines[1].split()[-1]
                brightness = level / 100.0
                subprocess.run(["xrandr", "--output", monitor, "--brightness", str(brightness)], check=True)
                return {"status": "ok", "message": f"Brillo ajustado a {level}%"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    return {"status": "error", "message": "brightnessctl y xrandr no disponibles."}


def lock_screen() -> dict:
    """Bloquea la pantalla."""
    for cmd in [
        ["loginctl", "lock-session"],
        ["gnome-screensaver-command", "-l"],
        ["xdg-screensaver", "lock"],
    ]:
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, check=True, timeout=5)
                return {"status": "ok", "message": "Pantalla bloqueada"}
            except Exception:
                continue
    return {"status": "error", "message": "No se pudo bloquear la pantalla."}


# ── File Management ────────────────────────────────────────────────────────────
def create_folder(path: str) -> dict:
    """Crea una carpeta (y carpetas intermedias si es necesario)."""
    try:
        expanded = os.path.expanduser(path)
        os.makedirs(expanded, exist_ok=True)
        return {"status": "ok", "message": f"Carpeta creada: {expanded}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def create_file(path: str, content: str = "") -> dict:
    """Crea un archivo con contenido opcional."""
    try:
        expanded = os.path.expanduser(path)
        parent = os.path.dirname(expanded)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(expanded, "w") as f:
            f.write(content)
        return {"status": "ok", "message": f"Archivo creado: {expanded}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def delete_path(path: str) -> dict:
    """Elimina un archivo o carpeta."""
    try:
        expanded = os.path.expanduser(path)
        if os.path.isdir(expanded):
            shutil.rmtree(expanded)
            return {"status": "ok", "message": f"Carpeta eliminada: {expanded}"}
        elif os.path.isfile(expanded):
            os.remove(expanded)
            return {"status": "ok", "message": f"Archivo eliminado: {expanded}"}
        else:
            return {"status": "error", "message": f"No existe: {expanded}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def list_directory(path: str = ".") -> dict:
    """Lista el contenido de un directorio."""
    try:
        expanded = os.path.expanduser(path)
        items = os.listdir(expanded)
        dirs  = sorted([i for i in items if os.path.isdir(os.path.join(expanded, i))])
        files = sorted([i for i in items if os.path.isfile(os.path.join(expanded, i))])
        return {
            "status": "ok",
            "path": expanded,
            "dirs": dirs,
            "files": files,
            "message": f"{len(dirs)} carpetas, {len(files)} archivos en {expanded}"
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def power(action: str = "shutdown") -> dict:
    cmds = {
        "shutdown": ["systemctl", "poweroff"],
        "reboot":   ["systemctl", "reboot"],
        "suspend":  ["systemctl", "suspend"],
    }
    if action not in cmds:
        return {"status": "error", "message": f"Acción desconocida: {action}"}
    try:
        subprocess.run(cmds[action])
        return {"status": "ok", "message": f"Ejecutando: {action}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def run_shell(cmd: str) -> dict:
    BLOCKED = ["rm -rf /", "mkfs", "dd if=", "> /dev/sd", ":(){ :|:&};:", "rm -rf ~",
               "chmod -R 777 /", "fork bomb"]
    for b in BLOCKED:
        if b in cmd:
            return {"status": "error", "message": "Comando bloqueado por seguridad."}
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15)
        return {"status": "ok", "stdout": r.stdout.strip(), "stderr": r.stderr.strip()}
    except subprocess.TimeoutExpired:
        return {"status": "error", "message": "Timeout: el comando tardó más de 15s"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
