import subprocess
import os
import shutil
import urllib.parse


def open_spotify() -> dict:
    """Abre Spotify (binario, flatpak o snap)."""
    # Binario directo
    try:
        subprocess.Popen(["spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": "Spotify iniciado"}
    except FileNotFoundError:
        pass

    # Flatpak
    try:
        subprocess.Popen(["flatpak", "run", "com.spotify.Client"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": "Spotify iniciado (flatpak)"}
    except FileNotFoundError:
        pass

    # Snap
    try:
        subprocess.Popen(["snap", "run", "spotify"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": "Spotify iniciado (snap)"}
    except FileNotFoundError:
        pass

    return {"status": "error", "message": "Spotify no encontrado. Instálalo primero."}


def open_youtube(query: str = "lofi hip hop") -> dict:
    """Abre YouTube con una búsqueda en el navegador."""
    try:
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "ok", "message": f"YouTube abierto: {query}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def play_youtube(query: str) -> dict:
    """Reproduce el primer resultado de YouTube directamente.
    Usa mpv + yt-dlp si están disponibles, sino abre en navegador."""
    if shutil.which("mpv") and shutil.which("yt-dlp"):
        try:
            url = f"ytdl://ytsearch1:{query}"
            subprocess.Popen(
                ["mpv", "--no-video", url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            return {"status": "ok", "message": f"Reproduciendo '{query}' desde YouTube"}
        except Exception:
            pass
    # Fallback: abrir en navegador
    return open_youtube(query)


def play_local(path: str) -> dict:
    """Reproduce un archivo local de audio/video."""
    if not os.path.exists(path):
        return {"status": "error", "message": f"Archivo no encontrado: {path}"}
    for cmd in [["mpv", "--no-video", path], ["vlc", "--intf", "dummy", path]]:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"Reproduciendo: {os.path.basename(path)}"}
        except FileNotFoundError:
            continue
    return {"status": "error", "message": "Instala mpv o vlc para reproducir archivos locales."}


def set_volume(level: int) -> dict:
    """Ajusta el volumen del sistema (0-100)."""
    try:
        level = max(0, min(100, level))
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"], check=True)
        return {"status": "ok", "message": f"Volumen ajustado a {level}%"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def stop_music() -> dict:
    """Detiene toda la reproducción de música."""
    # playerctl
    if shutil.which("playerctl"):
        try:
            subprocess.run(["playerctl", "stop"], stderr=subprocess.DEVNULL, timeout=3)
        except Exception:
            pass

    # Kill reproductores
    for player in ["mpv", "vlc"]:
        try:
            subprocess.run(["pkill", "-x", player], stderr=subprocess.DEVNULL)
        except Exception:
            pass
    return {"status": "ok", "message": "Música detenida"}


def media_control(action: str) -> dict:
    """Control de media via playerctl: play, pause, next, previous, play-pause, stop."""
    if not shutil.which("playerctl"):
        # Fallback sin playerctl para pause/stop
        if action in ("stop", "pause"):
            return stop_music()
        return {"status": "error", "message": "playerctl no instalado. Ejecuta: sudo apt install playerctl"}

    valid = {"play", "pause", "play-pause", "next", "previous", "stop"}
    if action not in valid:
        return {"status": "error", "message": f"Acción no válida: {action}"}

    try:
        subprocess.run(["playerctl", action], capture_output=True, text=True, timeout=5)
        labels = {
            "play":       "Reproducción iniciada",
            "pause":      "Reproducción pausada",
            "play-pause": "Reproducción alternada",
            "next":       "Siguiente canción",
            "previous":   "Canción anterior",
            "stop":       "Reproducción detenida",
        }
        return {"status": "ok", "message": labels.get(action, f"Acción '{action}' ejecutada")}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def get_now_playing() -> dict:
    """Obtiene la canción/media actual en reproducción."""
    if not shutil.which("playerctl"):
        return {"status": "error", "message": "playerctl no instalado"}
    try:
        title  = subprocess.run(["playerctl", "metadata", "title"],  capture_output=True, text=True, timeout=3).stdout.strip()
        artist = subprocess.run(["playerctl", "metadata", "artist"], capture_output=True, text=True, timeout=3).stdout.strip()
        status = subprocess.run(["playerctl", "status"],             capture_output=True, text=True, timeout=3).stdout.strip()

        if not title:
            return {"status": "ok", "message": "No hay nada reproduciéndose"}
        return {
            "status":  "ok",
            "title":   title,
            "artist":  artist or "Desconocido",
            "state":   status,
            "message": f"{'▶' if status == 'Playing' else '⏸'} {title} — {artist or 'Desconocido'}",
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
