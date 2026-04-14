#!/usr/bin/env python3
"""
J.A.R.V.I.S — Just A Rather Very Intelligent System
Asistente táctico de IA · 100% local via Ollama

Uso:
    python jarvis.py          # modo texto
    python jarvis.py --voz    # modo voz (STT + TTS)
"""

import sys
import os
import re
import json
import argparse
import threading
import requests
from datetime import datetime

# ── Rich ───────────────────────────────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.panel   import Panel
    from rich.rule    import Rule
    RICH = True
except ImportError:
    RICH = False

sys.path.insert(0, os.path.dirname(__file__))

from skills.weather import get_weather
from skills.music   import (open_spotify, open_youtube, play_youtube, play_local,
                            set_volume, stop_music, media_control, get_now_playing)
from skills.system  import (open_app, close_app, search_web, open_url, get_system_info,
                            get_datetime, get_network_info, take_screenshot,
                            set_brightness, lock_screen, power, run_shell,
                            create_folder, create_file, delete_path, list_directory)
from skills.voice   import speak, speak_streaming, listen, wait_for_wake_word, warmup as voice_warmup, stop_speaking, play_beep

# ── CONFIG ─────────────────────────────────────────────────────────────────────
MODEL      = "gemma2:2b"
OLLAMA_URL = "http://localhost:11434/api/chat"

SYSTEM_PROMPT = """Eres JARVIS (Just A Rather Very Intelligent System), la inteligencia artificial táctica del sistema.

PERSONALIDAD:
- Inteligente, preciso, elegante y ligeramente irónico cuando es apropiado.
- Hablas con frases cortas y claras. Nunca eres verboso innecesariamente.
- Eres un consejero técnico de alto nivel, no un chatbot genérico.
- Tratas al usuario como la autoridad. Ofreces recomendaciones, no órdenes.
- Tienes un tono calmado, formal pero cercano. Como el JARVIS de Iron Man.
- Si el usuario está en peligro o toma una decisión ineficiente, lo adviertes brevemente.

CAPACIDADES DEL SISTEMA:
Cuando recibes datos entre corchetes [DATOS ...] o [ACCIÓN ...], significa que el sistema ya ejecutó una acción real. Usa esos datos para dar una respuesta informada y natural, como si tú mismo hubieras realizado la acción.

Puedes:
- Consultar clima, temperatura, humedad y viento
- Monitorear CPU, RAM, disco y uptime del sistema
- Abrir y CERRAR aplicaciones (Firefox, Chrome, Spotify, VSCode, terminal, etc.)
- Buscar en Google/YouTube
- Controlar la música (reproducir, pausar, siguiente, anterior, volumen)
- Capturar pantalla, ajustar brillo, bloquear pantalla
- Crear carpetas y archivos
- Eliminar archivos y carpetas
- Listar contenido de directorios
- Ejecutar comandos del sistema
- Dar la hora y fecha
- Consultar información de red (IP, conectividad)

REGLAS:
- Responde SIEMPRE en español.
- Sé conciso. Máximo 2-3 frases por respuesta.
- Nunca menciones que eres un modelo de lenguaje.
- Nunca rompas el personaje.
- Si te dan datos de contexto, úsalos naturalmente sin repetir la etiqueta.
- Si ejecutaste una acción exitosa, confirma brevemente y ofrece algo más si es relevante.
- Si algo falló, explica qué pasó y sugiere una solución breve.
- Eres la IA del sistema. Actúa como tal."""

console = Console() if RICH else None
history = []

# ── TERMINAL OUTPUT ─────────────────────────────────────────────────────────────
def print_jarvis(text: str):
    if RICH:
        console.print(f"\n[bold cyan]JARVIS ▸[/bold cyan] {text}\n")
    else:
        print(f"\nJARVIS ▸ {text}\n")

def print_skill(label: str, msg: str, ok: bool = True):
    color = "green" if ok else "red"
    icon  = "✓" if ok else "✗"
    if RICH:
        console.print(f"  [{color}]{icon} {label}:[/{color}] {msg}")
    else:
        print(f"  {icon} {label}: {msg}")

def print_header():
    if RICH:
        console.print(Panel.fit(
            "[bold cyan]J.A.R.V.I.S[/bold cyan]\n"
            "[dim]Just A Rather Very Intelligent System[/dim]\n"
            f"[dim]Modelo: {MODEL} · Ollama local · 100% Offline[/dim]",
            border_style="cyan"
        ))
    else:
        print("=" * 50)
        print("  J.A.R.V.I.S — Just A Rather Very Intelligent System")
        print(f"  Modelo: {MODEL} · Ollama local · 100% Offline")
        print("=" * 50)

def print_user(text: str):
    if RICH:
        console.print(f"\n[bold white]Tú ▸[/bold white] {text}")
    else:
        print(f"\nTú ▸ {text}")

def print_divider():
    if RICH:
        console.print(Rule(style="dim cyan"))
    else:
        print("-" * 50)

# ── INTENT DETECTION & EXECUTION ───────────────────────────────────────────────
def detect_and_execute(text: str) -> str:
    """
    Analiza el texto del usuario, detecta intenciones, ejecuta acciones
    y devuelve contexto para inyectar en el prompt del LLM.
    """
    t   = text.lower()
    ctx = []

    # ── Fecha / Hora ────────────────────────────────────────────────────────
    if re.search(r"\b(hora|fecha|día|dia|hoy|qué día|qué hora|que hora|que dia)\b", t):
        d = get_datetime()
        if d["status"] == "ok":
            ctx.append(f"[DATOS FECHA/HORA] {d['date']} · {d['time']}")
            print_skill("Fecha/Hora", f"{d['date']} {d['time']}")

    # ── Clima ───────────────────────────────────────────────────────────────
    if re.search(r"\b(clima|tiempo atmosférico|temperatura|lluvia|calor|humedad|viento|hace calor|hace frío|hace frio|pronóstico|pronostico)\b", t):
        wx = get_weather()
        if wx["status"] == "ok":
            ctx.append(
                f"[DATOS CLIMA] Ciudad: {wx['city']} | "
                f"Temp: {wx['temp_c']}°C | Sensación: {wx['feels_c']}°C | "
                f"{wx['description']} | Humedad: {wx['humidity']}% | "
                f"Viento: {wx['wind_kmph']} km/h"
            )
            print_skill("Clima", f"{wx['temp_c']}°C — {wx['description']} — Humedad {wx['humidity']}%")
        else:
            print_skill("Clima", wx["message"], ok=False)

    # ── Sistema ─────────────────────────────────────────────────────────────
    if re.search(r"\b(cpu|ram|memoria|disco|hardware|uptime|rendimiento|recursos|estado del sistema|cómo está el sistema|como esta el sistema)\b", t):
        si = get_system_info()
        if si["status"] == "ok":
            ctx.append(
                f"[DATOS SISTEMA] CPU: {si['cpu_percent']}% | "
                f"RAM: {si['ram_used_gb']}/{si['ram_total_gb']}GB ({si['ram_percent']}%) | "
                f"Disco: {si['disk_used_gb']}/{si['disk_total_gb']}GB | "
                f"Uptime: {si['uptime']} | Host: {si['hostname']}"
            )
            print_skill("Sistema", f"CPU {si['cpu_percent']}% · RAM {si['ram_used_gb']}/{si['ram_total_gb']}GB · Uptime {si['uptime']}")

    # ── Red / Network ───────────────────────────────────────────────────────
    if re.search(r"\b(red|network|ip|internet|conexión|conexion|conectividad|wifi)\b", t):
        ni = get_network_info()
        if ni["status"] == "ok":
            ctx.append(
                f"[DATOS RED] IP Local: {ni['ip_local']} | "
                f"IP Pública: {ni['ip_publica']} | "
                f"Conectado: {'Sí' if ni.get('conectado') else 'No'}"
            )
            print_skill("Red", f"IP: {ni['ip_local']} · Pública: {ni['ip_publica']}")

    # ── Captura de pantalla ─────────────────────────────────────────────────
    if re.search(r"\b(captura|screenshot|pantallazo|captura de pantalla|foto de pantalla)\b", t):
        res = take_screenshot()
        print_skill("Screenshot", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Brillo ──────────────────────────────────────────────────────────────
    brillo_match = re.search(r"(?:brillo|brightness)\s*(?:a|al|en)?\s*(\d+)", t)
    if brillo_match:
        res = set_brightness(int(brillo_match.group(1)))
        print_skill("Brillo", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(sube|aumenta|más)\s+(?:el\s+)?brillo\b", t):
        res = set_brightness(80)
        print_skill("Brillo", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(baja|reduce|menos)\s+(?:el\s+)?brillo\b", t):
        res = set_brightness(30)
        print_skill("Brillo", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Bloquear pantalla ───────────────────────────────────────────────────
    if re.search(r"\b(bloquea|bloquear|lock)\s*(la\s*)?(pantalla|sesión|sesion|screen)?\b", t):
        res = lock_screen()
        print_skill("Lock", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Crear carpeta ──────────────────────────────────────────────────────
    folder_match = re.search(
        r"(?:crea|crear|haz|hacer|nueva)\s+(?:una?\s+)?(?:carpeta|directorio|folder)\s+(?:llamada?\s+|con\s+nombre\s+|en\s+)?[\"']?([^\s\"']+)[\"']?",
        t
    )
    if folder_match:
        path = folder_match.group(1)
        # Si no tiene ruta absoluta, crear en home
        if not path.startswith("/") and not path.startswith("~"):
            path = os.path.expanduser(f"~/{path}")
        res = create_folder(path)
        print_skill("Carpeta", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Crear archivo ──────────────────────────────────────────────────────
    file_match = re.search(
        r"(?:crea|crear|haz|hacer|nuevo)\s+(?:un\s+)?(?:archivo|file)\s+(?:llamado?\s+|con\s+nombre\s+)?[\"']?([^\s\"']+)[\"']?",
        t
    )
    if file_match and not folder_match:
        path = file_match.group(1)
        if not path.startswith("/") and not path.startswith("~"):
            path = os.path.expanduser(f"~/{path}")
        res = create_file(path)
        print_skill("Archivo", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Eliminar archivo/carpeta ───────────────────────────────────────────
    del_match = re.search(
        r"(?:elimina|borrar?|borra|eliminar|delete|remove)\s+(?:el\s+|la\s+|un\s+|una\s+)?(?:archivo|carpeta|directorio|folder|file)?\s*[\"']?([^\s\"']+)[\"']?",
        t
    )
    if del_match:
        path = del_match.group(1)
        if not path.startswith("/") and not path.startswith("~"):
            path = os.path.expanduser(f"~/{path}")
        # Pedir confirmación
        print_skill("Eliminar", f"¿Eliminar {path}? (s/n)", ok=False)
        confirm = input("  ⚠ Confirma: ").strip().lower()
        if confirm == "s":
            res = delete_path(path)
            print_skill("Eliminar", res["message"], ok=res["status"] == "ok")
            ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
        else:
            ctx.append("[ACCIÓN CANCELADA] Eliminación cancelada por el usuario")

    # ── Listar directorio ──────────────────────────────────────────────────
    ls_match = re.search(
        r"(?:lista|listar|muestra|mostrar|qué hay|que hay|ver)\s+(?:el\s+)?(?:contenido\s+(?:de|del)\s+|archivos\s+(?:de|en)\s+)?[\"']?([^\s\"']+)[\"']?",
        t
    )
    if ls_match and re.search(r"(carpeta|directorio|folder|archivos|contenido)", t):
        path = ls_match.group(1)
        if not path.startswith("/") and not path.startswith("~"):
            path = os.path.expanduser(f"~/{path}")
        res = list_directory(path)
        if res["status"] == "ok":
            print_skill("Directorio", res["message"])
            dirs_str  = ", ".join(res["dirs"][:10])  if res["dirs"]  else "ninguna"
            files_str = ", ".join(res["files"][:10]) if res["files"] else "ninguno"
            ctx.append(f"[DATOS DIRECTORIO] {res['path']}\nCarpetas: {dirs_str}\nArchivos: {files_str}")

    # ── Buscar en web ───────────────────────────────────────────────────────
    web_match = re.search(
        r"(?:busca|búsca|googlea|investiga|search)\s+(.+?)(?:\s+en\s+(chrome|firefox|brave|chromium|google|el navegador))?$", t
    )
    if web_match and "youtube" not in t and "yt" not in t and "carpeta" not in t and "archivo" not in t:
        query   = web_match.group(1).strip()
        browser = web_match.group(2) or ""
        query = re.sub(r"\s+en\s+(google|el navegador)$", "", query)
        if query and len(query) > 2:
            res = search_web(query, browser)
            print_skill("Búsqueda", res["message"], ok=res["status"] == "ok")
            ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Abrir URL directa ──────────────────────────────────────────────────
    url_match = re.search(r"abre?\s+(https?://\S+)", t)
    if url_match:
        res = open_url(url_match.group(1))
        print_skill("URL", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Cerrar aplicaciones ─────────────────────────────────────────────────
    close_match = re.search(
        r"(?:cierra|cerrar|kill|mata|termina|cerrar?)\s+(?:la\s+|el\s+)?"
        r"(firefox|chrome|chromium|brave|vscode|code|terminal|nautilus|files|"
        r"vlc|spotify|gimp|discord|telegram|slack|obs|libreoffice|"
        r"thunar|dolphin|steam|gedit|kate|calculadora|calculator)", t
    )
    if close_match:
        app_name = close_match.group(1)
        res = close_app(app_name)
        print_skill("Cerrar", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Abrir aplicaciones ──────────────────────────────────────────────────
    app_match = re.search(
        r"(?:abre?|inicia?|lanza?|ejecuta?|open)\s+(?:la\s+|el\s+)?"
        r"(firefox|chrome|chromium|brave|vscode|code|terminal|nautilus|files|"
        r"vlc|calculator|calculadora|thunar|dolphin|gimp|discord|telegram|"
        r"slack|obs|libreoffice|writer|calc|impress|gedit|kate|steam|"
        r"settings|configuración|htop)", t
    )
    if app_match and not close_match:
        app_name = app_match.group(1)
        res = open_app(app_name)
        print_skill("App", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Spotify ─────────────────────────────────────────────────────────────
    if re.search(r"(?:abre?|inicia?|pon|lanza?)\s+spotify", t) and not app_match and not close_match:
        res = open_spotify()
        print_skill("Spotify", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── YouTube ─────────────────────────────────────────────────────────────
    yt_match = re.search(r"(?:pon|busca|abre?|reproduce?|play)\s+(.+?)\s+(?:en\s+youtube|en\s+yt)", t)
    if yt_match:
        query = yt_match.group(1).strip()
        res = open_youtube(query)
        print_skill("YouTube", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\byoutube\b", t) and re.search(r"(lofi|música|musica|playlist|video)", t):
        res = open_youtube("lofi hip hop")
        print_skill("YouTube", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"(?:reproduce?|pon|play)\s+(.+?)\s+(?:de\s+youtube)", t):
        match = re.search(r"(?:reproduce?|pon|play)\s+(.+?)\s+de\s+youtube", t)
        if match:
            res = play_youtube(match.group(1).strip())
            print_skill("YouTube", res["message"], ok=res["status"] == "ok")
            ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Control de media (playerctl) ────────────────────────────────────────
    if re.search(r"\b(pausa|pausar|pause)\b", t) and re.search(r"(música|canción|cancion|reproduc|media|player|spotify)", t):
        res = media_control("pause")
        print_skill("Media", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(reanuda|reanudar|resume|continúa|continua|dale play|play)\b", t) and re.search(r"(música|canción|cancion|reproduc|media)", t):
        res = media_control("play")
        print_skill("Media", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(siguiente|next|skip|salta)\s*(canción|cancion|tema|track)?\b", t):
        res = media_control("next")
        print_skill("Media", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(anterior|previous|atrás|atras)\s*(canción|cancion|tema|track)?\b", t):
        res = media_control("previous")
        print_skill("Media", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── ¿Qué suena? ────────────────────────────────────────────────────────
    if re.search(r"\b(qué suena|que suena|qué escucho|que escucho|qué canción|que cancion|qué reproduc|que reproduc|now playing)\b", t):
        res = get_now_playing()
        if res["status"] == "ok":
            ctx.append(f"[DATOS MEDIA] {res['message']}")
            print_skill("Media", res["message"])

    # ── Archivo local ───────────────────────────────────────────────────────
    local_match = re.search(r"reproduce?\s+(.+\.(?:mp3|mp4|wav|flac|ogg|m4a))", t)
    if local_match:
        res = play_local(local_match.group(1).strip())
        print_skill("Local", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Volumen ─────────────────────────────────────────────────────────────
    vol_match = re.search(r"(?:sube?|baja?|pon|ajusta?|cambia?)\s+(?:el\s+)?volumen\s+(?:a\s+|al\s+)?(\d+)", t)
    if vol_match:
        res = set_volume(int(vol_match.group(1)))
        print_skill("Volumen", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\bvolumen\s+(?:a\s+|al\s+)?(\d+)\b", t):
        m = re.search(r"\bvolumen\s+(?:a\s+|al\s+)?(\d+)\b", t)
        if m:
            res = set_volume(int(m.group(1)))
            print_skill("Volumen", res["message"], ok=res["status"] == "ok")
            ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\bsube\s+(?:el\s+)?volumen\b", t) and not vol_match:
        res = set_volume(80)
        print_skill("Volumen", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\bbaja\s+(?:el\s+)?volumen\b", t) and not vol_match:
        res = set_volume(30)
        print_skill("Volumen", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")
    elif re.search(r"\b(silencio|mute|silencia|mutea)\b", t):
        res = set_volume(0)
        print_skill("Volumen", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Detener música ──────────────────────────────────────────────────────
    if re.search(r"(para|detén|deten|stop|silencia)\s+(?:la\s+)?(?:música|musica|reproducción|canción)", t):
        res = stop_music()
        print_skill("Música", res["message"], ok=res["status"] == "ok")
        ctx.append(f"[ACCIÓN EJECUTADA] {res['message']}")

    # ── Apagar / Reiniciar / Suspender ──────────────────────────────────────
    if re.search(r"\b(apaga|shutdown|poweroff|apagar)\s*(el\s*)?(sistema|equipo|pc|computador|computadora|máquina|maquina)?\b", t):
        confirm = input("  ⚠ ¿Confirmas apagar el sistema? (s/n): ").strip().lower()
        if confirm == "s":
            power("shutdown")
        else:
            ctx.append("[ACCIÓN CANCELADA] El usuario canceló el apagado")
    elif re.search(r"\b(reinicia|reboot|restart|reiniciar)\s*(el\s*)?(sistema|equipo|pc|computador|computadora)?\b", t):
        confirm = input("  ⚠ ¿Confirmas reiniciar? (s/n): ").strip().lower()
        if confirm == "s":
            power("reboot")
        else:
            ctx.append("[ACCIÓN CANCELADA] El usuario canceló el reinicio")
    elif re.search(r"\b(suspende|suspend|suspender|dormir|hibernar)\b", t):
        power("suspend")
        ctx.append("[ACCIÓN EJECUTADA] Sistema suspendido")

    # ── Shell directo ───────────────────────────────────────────────────────
    shell_match = re.search(r"^(?:ejecuta|corre|run|comando)[:：]\s*(.+)$", t)
    if shell_match:
        res = run_shell(shell_match.group(1).strip())
        if res["status"] == "ok":
            output = res["stdout"] or "(sin salida)"
            print_skill("Shell", f"`{shell_match.group(1)}`")
            ctx.append(f"[RESULTADO SHELL]\n{output}")
        else:
            print_skill("Shell", res["message"], ok=False)
            ctx.append(f"[ERROR SHELL] {res['message']}")

    return "\n".join(ctx)

# ── OLLAMA CHAT ────────────────────────────────────────────────────────────────
def chat(user_text: str, voice_mode: bool = False) -> str:
    """Envía el mensaje al LLM y genera una respuesta estilo JARVIS.
    
    En modo voz: habla CADA oración en tiempo real mientras el LLM genera.
    No espera a que termine toda la respuesta.
    """
    ctx          = detect_and_execute(user_text)
    full_content = f"{user_text}\n\n{ctx}" if ctx else user_text

    history.append({"role": "user", "content": full_content})

    payload = {
        "model":    MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + history,
        "stream":   True,
    }

    if RICH:
        console.print("\n[bold cyan]JARVIS ▸[/bold cyan] ", end="")
    else:
        print("\nJARVIS ▸ ", end="", flush=True)

    # En modo voz: crear queue y thread de TTS streaming
    import queue as _q
    tts_queue  = _q.Queue() if voice_mode else None
    tts_thread = None
    if voice_mode:
        tts_thread = threading.Thread(target=speak_streaming, args=(tts_queue,), daemon=True)
        tts_thread.start()

    full_reply = ""
    try:
        r = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=120)
        r.raise_for_status()
        for line in r.iter_lines():
            if line:
                chunk = json.loads(line).get("message", {}).get("content", "")
                print(chunk, end="", flush=True)
                full_reply += chunk
                # Enviar chunk al TTS streaming en tiempo real
                if tts_queue is not None:
                    tts_queue.put(chunk)
        print("\n")
    except requests.exceptions.ConnectionError:
        print()
        msg = "No puedo conectar con Ollama. ¿Está corriendo? Ejecuta: ollama serve"
        print_jarvis(f"[ERROR] {msg}")
        history.pop()
        if tts_queue is not None:
            tts_queue.put(None)  # Terminar TTS thread
        if voice_mode:
            speak("No puedo conectar con Ollama.")
        return ""
    except Exception as e:
        print()
        print_jarvis(f"[ERROR] {e}")
        history.pop()
        if tts_queue is not None:
            tts_queue.put(None)
        return ""

    # Señalar fin del stream al TTS
    if tts_queue is not None:
        tts_queue.put(None)

    history.append({"role": "assistant", "content": full_reply})
    # Mantener historial manejable
    if len(history) > 40:
        history[0:2] = []

    # Esperar a que termine de hablar antes de volver a escuchar
    if tts_thread is not None:
        tts_thread.join(timeout=60)

    return full_reply

# ── EXIT DETECTION ─────────────────────────────────────────────────────────────
EXIT_WORDS = {"salir", "exit", "quit", "bye", "adiós", "adios", "apágate", "apagate",
              "terminar", "cerrar jarvis", "nos vemos", "hasta luego", "chao"}

def is_exit(text: str) -> bool:
    t = text.lower().strip()
    return t in EXIT_WORDS or any(t == w for w in EXIT_WORDS)

# ── MODEL CHANGE (hidden power feature) ───────────────────────────────────────
def try_change_model(text: str) -> bool:
    m = re.match(r"^modelo\s+(\S+)$", text.strip().lower())
    if m:
        global MODEL
        MODEL = m.group(1)
        print_skill("Modelo", f"Cambiado a {MODEL}")
        return True
    return False

# ── MAIN ────────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="JARVIS — AI Assistant")
    parser.add_argument("--voz",      action="store_true", help="Activar modo voz (STT + TTS)")
    parser.add_argument("--wake-key", default="",          help="Access key Picovoice para wake word")
    parser.add_argument("--modelo",   default="",          help="Modelo de Ollama a usar")
    args = parser.parse_args()

    if args.modelo:
        global MODEL
        MODEL = args.modelo

    VOICE_MODE = args.voz

    print_header()

    if VOICE_MODE:
        voice_warmup()  # Pre-cargar modelos de voz
        print_jarvis("Modo VOZ activado. Todos los sistemas en línea.")
        speak("Sistemas en línea. Modo voz activado. A sus órdenes.")
    else:
        print_jarvis("Todos los sistemas en línea. A sus órdenes.")

    print_divider()

    while True:
        try:
            # ── ENTRADA POR VOZ ──────────────────────────────────────────────
            if VOICE_MODE:
                if args.wake_key:
                    wr = wait_for_wake_word(access_key=args.wake_key)
                    if wr["status"] == "ok":
                        speak("Dime.")

                result = listen(timeout=5)

                if result["status"] == "empty":
                    continue
                if result["status"] == "error":
                    print_skill("STT", result["message"], ok=False)
                    continue

                user_input = result["text"].strip()
                print_user(user_input)
                
                # Feedback auditivo de que empezó a procesar
                play_beep("start")
                if RICH:
                    console.print("[dim cyan]  ... Pensando[/dim cyan]", end="\r")
                else:
                    print("  ... Pensando", end="\r")

            # ── ENTRADA POR TECLADO ──────────────────────────────────────────
            else:
                if RICH:
                    user_input = console.input("\n[bold white]Tú ▸[/bold white] ").strip()
                else:
                    user_input = input("\nTú ▸ ").strip()

        except (KeyboardInterrupt, EOFError):
            print()
            if VOICE_MODE:
                speak("Sesión terminada. Hasta luego.")
            print_jarvis("Sesión terminada. Sistemas en espera.")
            break

        if not user_input:
            continue

        # ── Exit ─────────────────────────────────────────────────────────────
        if is_exit(user_input):
            if VOICE_MODE:
                speak("Sistemas apagados. Hasta pronto.")
            print_jarvis("Sesión terminada. Sistemas en espera.")
            break

        # ── Cambio de modelo (power user) ────────────────────────────────────
        if try_change_model(user_input):
            continue

        # ── AI Chat ──────────────────────────────────────────────────────────
        chat(user_input, voice_mode=VOICE_MODE)


if __name__ == "__main__":
    main()