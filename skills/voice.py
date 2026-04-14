"""
JARVIS — Voice Skill (Real-Time Edition)
STT : vosk      (offline, español) — modelo persistente
TTS : piper-tts (offline, español) — con fallback a espeak-ng
Wake: pvporcupine (opcional)

Optimizaciones clave:
  - El modelo vosk se carga UNA vez y se reutiliza (cero latencia después del primer uso).
  - Detección de voz activa (VAD) para cortar rápido cuando el usuario deja de hablar.
  - TTS puede ejecutarse mientras el LLM aún genera texto (streaming).
  - Bloqueo de micrófono durante TTS para evitar que JARVIS se escuche a sí mismo.

Instalación:
    pip install vosk piper-tts sounddevice pvporcupine

Modelos en assistant/models/:
    STT: https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip
    TTS: https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx
         https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx.json
"""

import os
import re
import queue
import json
import time
import tempfile
import subprocess
import threading

# ── Rutas de modelos ───────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.dirname(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
VOSK_MODEL = os.path.join(MODELS_DIR, "vosk-model-small-es-0.42") # Modelo small
PIPER_MODEL= os.path.join(MODELS_DIR, "es_ES-davefx-medium.onnx")

# ── Estado global ──────────────────────────────────────────────────────────────
_vosk_model   = None       # Modelo vosk cargado (persistente)
_piper_voice  = None       # Voz piper cargada (persistente)
_tts_lock     = threading.Lock()   # Evita TTS concurrentes
_speaking     = threading.Event()  # Se señaliza mientras JARVIS habla
_tts_process  = None       # Proceso de aplay actual (para cancelar)

# ── Lazy imports ───────────────────────────────────────────────────────────────
def _import_vosk():
    try:
        from vosk import Model, KaldiRecognizer
        return Model, KaldiRecognizer
    except ImportError:
        return None, None

def _import_sounddevice():
    try:
        import sounddevice as sd
        return sd
    except ImportError:
        return None

def _import_piper():
    try:
        from piper.voice import PiperVoice
        return PiperVoice
    except ImportError:
        return None

# ── Cargar modelo vosk UNA vez ─────────────────────────────────────────────────
def _get_vosk_model():
    """Carga el modelo vosk una sola vez y lo reutiliza."""
    global _vosk_model
    if _vosk_model is not None:
        return _vosk_model
    Model, _ = _import_vosk()
    if Model is None:
        return None
    if not os.path.exists(VOSK_MODEL):
        return None
    _vosk_model = Model(VOSK_MODEL)
    return _vosk_model

# ── Cargar voz piper UNA vez ───────────────────────────────────────────────────
def _get_piper():
    """Carga la voz piper una sola vez y la reutiliza."""
    global _piper_voice
    if _piper_voice is not None:
        return _piper_voice
    PiperVoice = _import_piper()
    if PiperVoice is None:
        return None
    if not os.path.exists(PIPER_MODEL):
        return None
    _piper_voice = PiperVoice.load(PIPER_MODEL)
    return _piper_voice

# ── Limpieza de texto para TTS ─────────────────────────────────────────────────
def clean_for_tts(text: str) -> str:
    """Limpia texto para que la síntesis de voz suene natural."""
    # Eliminar bloques de código
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"`[^`]+`", "", text)
    # Eliminar URLs
    text = re.sub(r"https?://\S+", "", text)
    # Eliminar markdown
    text = re.sub(r"[*_~#>]+", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Eliminar emojis comunes
    text = re.sub(
        r"[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
        r"\U0001F1E0-\U0001F1FF\U00002702-\U000027B0\U0001F900-\U0001F9FF"
        r"\U0001FA00-\U0001FA6F\U0001FA70-\U0001FAFF\U00002600-\U000026FF]+",
        "", text
    )
    # Reemplazar viñetas
    text = re.sub(r"^[\s]*[-•]\s*", ". ", text, flags=re.MULTILINE)
    # Limpiar espacios y saltos de línea excesivos
    text = re.sub(r"\n{2,}", ". ", text)
    text = re.sub(r"\n", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    # Eliminar caracteres especiales que suenan mal en TTS
    text = re.sub(r"[{}()\[\]|\\/\<\>^%$@&=+]", "", text)
    return text.strip()

# ── Cancelar TTS en curso ─────────────────────────────────────────────────────
def stop_speaking():
    """Cancela cualquier TTS en curso (aplay o sounddevice)."""
    global _tts_process
    
    # Detener sounddevice
    sd = _import_sounddevice()
    if sd:
        try:
            sd.stop()
        except:
            pass
            
    # Detener proceso externo (aplay/espeak)
    if _tts_process and _tts_process.poll() is None:
        _tts_process.terminate()
        _tts_process = None
        
    _speaking.clear()

def play_beep(type="start"):
    """Reproduce un sonido corto táctico."""
    sd = _import_sounddevice()
    import numpy as np
    if not sd: return
    
    fs = 44100
    duration = 0.05
    if type == "start":
        f = 800
    else:
        f = 400
        
    t = np.linspace(0, duration, int(fs * duration), False)
    # Onda senoidal suave con fade out
    note = np.sin(f * t * 2 * np.pi) * 0.1
    fade = np.linspace(1.0, 0.0, len(note))
    note = (note * fade).astype(np.float32)
    
    sd.play(note, fs)
    # No esperamos (wait) para no bloquear el flujo

# ── TTS ────────────────────────────────────────────────────────────────────────
def speak(text: str) -> dict:
    """
    Sintetiza texto a voz y lo reproduce.
    - Limpia el texto antes de sintetizar.
    - Señaliza _speaking para que listen() no capture la propia voz de JARVIS.
    - Usa piper-tts si está disponible, si no usa espeak como fallback.
    """
    global _tts_process

    clean = clean_for_tts(text)
    if not clean:
        return {"status": "ok", "engine": "skip", "message": "Nada que hablar"}

    with _tts_lock:
        _speaking.set()  # Señalizar que JARVIS está hablando
        try:
            # Intentar con piper
            voice = _get_piper()
            if voice:
                try:
                    import numpy as np
                    sd = _import_sounddevice()
                    if sd is None:
                        raise ImportError("sounddevice not available")
                    
                    # Piper synthesize returns Iterable[AudioChunk]
                    # Each chunk represents a sentence or part of it
                    for chunk in voice.synthesize(clean):
                        # chunk.audio_float_array is already float32 (-1.0 to 1.0)
                        sd.play(chunk.audio_float_array, chunk.sample_rate)
                        sd.wait()
                    
                    return {"status": "ok", "engine": "piper"}
                except Exception as e:
                    return {"status": "error", "message": f"Piper error: {str(e)}"}

            # Fallback: espeak-ng
            try:
                _tts_process = subprocess.Popen(
                    ["espeak-ng", "-v", "es", "-s", "170", "-p", "40", clean],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                _tts_process.wait()
                return {"status": "ok", "engine": "espeak-ng"}
            except FileNotFoundError:
                pass

            # Fallback: espeak clásico
            try:
                _tts_process = subprocess.Popen(
                    ["espeak", "-v", "es", "-s", "170", "-p", "40", clean],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                _tts_process.wait()
                return {"status": "ok", "engine": "espeak"}
            except FileNotFoundError:
                pass

            return {"status": "error", "message": "No hay motor TTS disponible. Instala espeak-ng o piper-tts."}

        finally:
            _speaking.clear()  # JARVIS dejó de hablar
            _tts_process = None

# ── TTS Streaming (habla frase por frase mientras el LLM genera) ───────────────
def speak_streaming(text_queue: queue.Queue):
    """
    Consume frases de un queue y las habla secuencialmente.
    Llamar desde un thread. Enviar None al queue para terminar.
    """
    buffer = ""
    while True:
        try:
            chunk = text_queue.get(timeout=30)
        except queue.Empty:
            break

        if chunk is None:
            # Fin del stream – hablar lo que quede en buffer
            if buffer.strip():
                speak(buffer)
            break

        buffer += chunk
        # Hablar cuando tengamos una oración completa
        # Buscar delimitadores de frase: . ! ? ; : \n
        while True:
            match = re.search(r'[.!?;:\n]', buffer)
            if match:
                pos = match.end()
                sentence = buffer[:pos].strip()
                buffer = buffer[pos:]
                if sentence and len(sentence) > 3:
                    speak(sentence)
            else:
                break

# ── STT ────────────────────────────────────────────────────────────────────────
def listen(timeout: int = 5, samplerate: int = 16000) -> dict:
    """
    Escucha el micrófono y transcribe a texto usando vosk.
    
    Optimizaciones vs versión anterior:
      - Modelo vosk persistente (no se recarga cada llamada).
      - Timeout de silencio reducido a 5s para respuesta rápida.
      - VAD: cuenta silencio real basado en energía del audio.
      - No escucha mientras JARVIS está hablando (evita feedback).
    """
    _, KaldiRecognizer = _import_vosk()
    sd = _import_sounddevice()

    if KaldiRecognizer is None:
        return {"status": "error", "message": "vosk no instalado. Ejecuta: pip install vosk"}
    if sd is None:
        return {"status": "error", "message": "sounddevice no instalado. Ejecuta: pip install sounddevice"}

    model = _get_vosk_model()
    if model is None:
        return {
            "status": "error",
            "message": f"Modelo vosk no encontrado en {VOSK_MODEL}. Descárgalo de alphacephei.com/vosk/models"
        }

    # Esperar si JARVIS aún está hablando
    if _speaking.is_set():
        _speaking.wait()  # Espera a que termine de hablar
        time.sleep(0.3)   # Pausa breve para que el audio se disipe

    try:
        rec = KaldiRecognizer(model, samplerate)
        q   = queue.Queue()

        def callback(indata, frames, time_info, status):
            if not _speaking.is_set():  # No capturar audio mientras JARVIS habla
                q.put(bytes(indata))

        text = ""
        got_voice = False  # ¿Detectamos voz alguna vez?
        
        with sd.RawInputStream(samplerate=samplerate, blocksize=4000,
                                dtype="int16", channels=1, callback=callback):
            print("🎙 Escuchando...", flush=True)
            silence_count = 0
            # Timeout mucho más agresivo para tiempo real
            max_silence_before_voice = timeout
            max_silence_after_voice = 1.0  # Bajado de 2.0 a 1.0 para respuesta inmediata

            while True:
                try:
                    data = q.get(timeout=0.5)
                    
                    # Calcular energía simple para VAD
                    import numpy as np
                    audio = np.frombuffer(data, dtype=np.int16)
                    
                    # Normalización simple para mejorar STT en micros lejanos/debiles
                    max_val = np.max(np.abs(audio))
                    if max_val > 0 and max_val < 5000:
                        audio = (audio * (15000 / max_val)).astype(np.int16)
                        data = audio.tobytes()

                    energy = np.sqrt(np.mean(audio.astype(float)**2))
                    is_voice = energy > 250  # Umbral un poco más sensible
                    
                    if rec.AcceptWaveform(data):
                        result = json.loads(rec.Result())
                        chunk  = result.get("text", "").strip()
                        if chunk:
                            text += " " + chunk
                            silence_count = 0
                            got_voice = True
                            print(f"  ✓ {chunk}", flush=True)
                        else:
                            silence_count += 1
                    else:
                        partial = json.loads(rec.PartialResult()).get("partial", "")
                        if partial:
                            got_voice = True
                            silence_count = 0
                            print(f"  ... {partial}    ", end="\r", flush=True)
                        elif not is_voice:
                            silence_count += 0.5

                    # Decidir cuándo cortar
                    current_max = max_silence_after_voice if got_voice else max_silence_before_voice
                    if silence_count >= current_max:
                        break

                except queue.Empty:
                    silence_count += 1
                    current_max = max_silence_after_voice if got_voice else max_silence_before_voice
                    if silence_count >= current_max:
                        break

        # Resultado final
        final = json.loads(rec.FinalResult()).get("text", "").strip()
        if final:
            text += " " + final
        text = text.strip()

        if not text:
            return {"status": "empty", "text": ""}
        print(f"  📝 \"{text}\"", flush=True)
        return {"status": "ok", "text": text}

    except Exception as e:
        return {"status": "error", "message": str(e)}

# ── Pre-calentar modelos ───────────────────────────────────────────────────────
def warmup():
    """Pre-carga los modelos para que la primera interacción sea rápida."""
    print("  ⏳ Cargando modelos de voz...", flush=True)
    t0 = time.time()
    model = _get_vosk_model()
    voice = _get_piper()
    dt = time.time() - t0
    engines = []
    if model:
        engines.append("STT(vosk)")
    if voice:
        engines.append("TTS(piper)")
    else:
        engines.append("TTS(espeak)")
    print(f"  ✓ Modelos listos: {', '.join(engines)} [{dt:.1f}s]", flush=True)

# ── WAKE WORD (opcional) ───────────────────────────────────────────────────────
def wait_for_wake_word(keyword: str = "jarvis", access_key: str = "") -> dict:
    """
    Espera a que se diga la wake word antes de activar el micrófono.
    Requiere una access key gratuita de console.picovoice.io
    Si no hay access_key, se omite y se escucha siempre.
    """
    if not access_key:
        return {"status": "skip", "message": "Sin wake word configurado"}

    try:
        import pvporcupine
        import sounddevice as sd
        import numpy as np

        porcupine = pvporcupine.create(
            access_key=access_key,
            keywords=[keyword]
        )
        print(f"  💤 Esperando wake word '{keyword}'...", flush=True)

        with sd.InputStream(samplerate=porcupine.sample_rate,
                            channels=1, dtype="int16",
                            blocksize=porcupine.frame_length) as stream:
            while True:
                pcm, _ = stream.read(porcupine.frame_length)
                pcm    = pcm.flatten().tolist()
                idx    = porcupine.process(pcm)
                if idx >= 0:
                    porcupine.delete()
                    return {"status": "ok", "message": f"Wake word '{keyword}' detectada"}

    except ImportError:
        return {"status": "error", "message": "pvporcupine no instalado"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ── TEST RÁPIDO ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=== Test del módulo de voz ===\n")
    
    warmup()

    print("\nTest TTS...")
    r = speak("Hola, soy JARVIS. Sistemas de voz en línea.")
    print(f"TTS: {r}")

    print("\nTest STT (habla algo durante 5 segundos)...")
    r = listen(timeout=5)
    print(f"STT: {r}")
