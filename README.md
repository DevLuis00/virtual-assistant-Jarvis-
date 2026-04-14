# J.A.R.V.I.S
**Just A Rather Very Intelligent System**
Asistente táctico personal de IA · 100% local via Ollama

## Arquitectura
```
assistant/
├── jarvis.py           # Motor principal — todo pasa por la IA
├── requirements.txt    # Dependencias Python
├── models/             # Modelos STT/TTS offline
│   ├── vosk-model-small-es-0.42/
│   ├── es_ES-davefx-medium.onnx
│   └── es_ES-davefx-medium.onnx.json
└── skills/
    ├── weather.py      # Clima en tiempo real (wttr.in)
    ├── music.py        # Spotify, YouTube, playerctl, archivos locales
    ├── system.py       # Apps, CPU/RAM, búsqueda web, captura, brillo, red
    └── voice.py        # STT (vosk) + TTS (piper/espeak) + wake word
```

## Instalación
```bash
# Dependencias Python
pip install -r requirements.txt

# TTS (al menos uno)
sudo dnf install -y espeak-ng       # básico
pip install piper-tts               # mejor calidad (descargar modelo)

# Control de media (opcional pero recomendado)
sudo dnf install -y playerctl

# Captura de pantalla
sudo dnf install -y scrot           # o gnome-screenshot

# Brillo
sudo dnf install -y brightnessctl
```

## Uso
```bash
# Terminal 1 — Ollama
ollama serve

# Terminal 2 — JARVIS (modo texto)
python jarvis.py

# Modo voz (STT + TTS)
python jarvis.py --voz

# Con modelo específico
python jarvis.py --modelo llama3.2

# Modo voz con wake word
python jarvis.py --voz --wake-key TU_PICOVOICE_KEY
```

## Capacidades
| Categoría        | Ejemplos                                                    |
|------------------|-------------------------------------------------------------|
| **Conversación** | Cualquier pregunta — todo pasa por la IA                    |
| **Clima**        | "¿Qué clima hace?" · "¿Está lloviendo?"                    |
| **Sistema**      | "¿Cómo está el sistema?" · "¿Cuánta RAM queda?"            |
| **Apps**         | "Abre Firefox" · "Lanza VSCode" · "Abre la terminal"       |
| **Búsqueda**     | "Busca recetas de pasta" · "Googlea noticias de hoy"        |
| **YouTube**      | "Pon lofi en YouTube" · "Busca tutoriales de Python en YT"  |
| **Música**       | "Abre Spotify" · "Pausa" · "Siguiente canción" · "Volumen 60" |
| **Hora/Fecha**   | "¿Qué hora es?" · "¿Qué día es hoy?"                       |
| **Red**          | "¿Cuál es mi IP?" · "¿Estoy conectado?"                    |
| **Screenshot**   | "Captura de pantalla" · "Toma un pantallazo"                |
| **Brillo**       | "Sube el brillo" · "Brillo a 50"                            |
| **Bloqueo**      | "Bloquea la pantalla"                                       |
| **Shell**        | "comando: ls -la" · "ejecuta: df -h"                       |
| **Power**        | "Apaga el sistema" · "Reinicia" · "Suspender"               |

## Cambiar modelo en caliente
```
modelo llama3.2
modelo gemma2:9b
modelo mistral
```

## Fase Raspberry Pi
El mismo código funciona en la Pi 5. Activa modo voz con:
```bash
python jarvis.py --voz
```
Modelos necesarios en `models/`:
- **STT**: [vosk-model-small-es-0.42](https://alphacephei.com/vosk/models)
- **TTS**: [piper es_ES-davefx-medium](https://huggingface.co/rhasspy/piper-voices)
- **Wake word**: pvporcupine (requiere key gratuita de [console.picovoice.io](https://console.picovoice.io))
