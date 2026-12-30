"""All Free.ai calls live here."""
import os
from urllib.parse import urljoin
import requests
from dotenv import load_dotenv

load_dotenv()
BASE = "https://api.free.ai/v1/"

class APIError(Exception):
    pass

def key():
    return os.getenv("FREEAI_API_KEY", "").strip()

def _post(path, **kw):
    if not key():
        raise APIError("No API key. Add FREEAI_API_KEY to your .env file and restart.")
    try:
        r = requests.post(BASE + path, headers={"Authorization": f"Bearer {key()}"}, timeout=180, **kw)
        data = r.json()
    except requests.RequestException as e:
        raise APIError(f"Could not reach Free.ai ({type(e).__name__}). Check your internet and retry.")
    except ValueError:
        raise APIError(f"Free.ai returned an unreadable response (HTTP {r.status_code}).")
    if not r.ok:
        err = data.get("error", data)
        msg = err.get("message", err) if isinstance(err, dict) else err
        raise APIError(f"HTTP {r.status_code}: {msg}")
    return data

def _download(data):
    url = data.get("image_url") or data.get("audio_url") or data.get("output_url") or data.get("url")
    if not url:
        raise APIError(f"No output_url in response. Fields received: {list(data)}")
    try:
        r = requests.get(urljoin(BASE, url), timeout=180)
        r.raise_for_status()
    except requests.RequestException:
        raise APIError("The file was generated but could not be downloaded.")
    return r.content

def chat(history):
    data = _post("chat/", json={"model": os.getenv("CHAT_MODEL", "qwen7b"), "messages": history})
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise APIError("The chat response had an unexpected shape.")

def image(prompt, w, h):
    return _download(_post("image/generate/", json={
        "model": os.getenv("IMAGE_MODEL", "sdxl"), "prompt": prompt, "width": w, "height": h}))

def speak(text, voice, speed):
    return _download(_post("tts/", json={
        "model": "kokoro", "voice": voice, "text": text[:2000], "speed": speed, "format": "mp3"}))

def transcribe(wav):
    data = _post("stt/", files={"audio": ("speech.wav", wav, "audio/wav")},
                 data={"model": os.getenv("STT_MODEL", "whisper"), "language": "auto"})
    text = (data.get("text") or data.get("transcript") or "").strip()
    if not text:
        raise APIError(f"No transcript returned. Fields received: {list(data)}")
    return text
