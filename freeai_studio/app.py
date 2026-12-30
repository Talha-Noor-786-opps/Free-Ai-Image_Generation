import hashlib, io
from datetime import datetime
import streamlit as st
from PIL import Image, ImageOps
import api
from pathlib import Path
LOGO = str(Path(__file__).parent / "assets" / "logo.svg")

st.set_page_config(page_title="Free.ai Studio", page_icon=LOGO, layout="wide")
SIZES = {"Square": (1024, 1024, "1:1"), "Portrait": (1024, 1536, "2:3"),
         "Landscape": (1536, 1024, "3:2"), "Widescreen": (1536, 1024, "3:2"),
         "Story": (1024, 1536, "2:3")}
VIEWS = [":material/chat: Chat", ":material/image: Image Studio", ":material/graphic_eq: Voice Settings"]
CHAT, IMAGE, VOICE = VIEWS
s = st.session_state
for k, v in dict(messages=[], view=CHAT, mode="Text", started=False, run=0, heard=None,
                 status=None, speak=True, voice="af_heart", speed=1.0).items():
    s.setdefault(k, v)
for k in ("speak", "voice", "speed", "mode"):
    s[k] = s[k]  # keep settings when their widget is not on screen

def reset(go_home):
    s.messages, s.heard, s.started = [], None, False
    s.run += 1
    if go_home:
        s.view = CHAT

def open_view(view, mode="Text"):
    s.view, s.mode, s.started = view, mode, True

def now():
    return datetime.now().strftime("%H:%M")

def call(label, fn, *args):
    try:
        with st.spinner(label):
            out = fn(*args)
        s.status = True
        return out
    except api.APIError as e:
        s.status = False
        st.error(str(e))

def show(i, m):
    with st.chat_message(m["role"]):
        st.write(m["content"])
        if "image" in m:
            img = m["image"]
            st.image(img["bytes"], width="stretch")
            st.caption(f"Generated {img['original']} · exported {img['final']} · {img['format']}")
            st.download_button("Download image", img["bytes"], f"freeai_generated_image.{img['ext']}",
                               f"image/{img['format'].lower()}", key=f"img{i}")
        if "audio" in m:
            st.audio(m["audio"], format="audio/mp3")
            st.download_button("Download audio", m["audio"], "freeai_reply.mp3", "audio/mpeg", key=f"aud{i}")
        st.caption(m["time"])

def respond(text):
    s.messages.append({"role": "user", "content": text, "time": now()})
    history = [{"role": m["role"], "content": m["content"]} for m in s.messages if "image" not in m]
    reply = call("Thinking…", api.chat, history[-12:])
    if reply is None:
        return False
    msg = {"role": "assistant", "content": reply, "time": now()}
    if s.speak:
        audio = call("Creating voice…", api.speak, reply, s.voice, s.speed)
        if audio:
            msg["audio"] = audio
    s.messages.append(msg)
    return True

def make_image(prompt, name):
    w, h, _ = SIZES[name]
    try:
        with st.spinner("Painting…"):
            try:
                raw = api.image(prompt, w, h)
            except api.APIError as e:
                if not str(e).startswith("HTTP 400") or (w, h) == (1024, 1024):
                    raise
                st.info(f"The model rejected {w}×{h}, so a 1024×1024 image will be padded to fit.")
                raw = api.image(prompt, 1024, 1024)
        pic = Image.open(io.BytesIO(raw))
        fmt, original = pic.format, pic.size
        if pic.size != (w, h):
            out = io.BytesIO()
            ImageOps.pad(pic.convert("RGB"), (w, h), color="#0B1020").save(out, fmt, quality=95)
            raw = out.getvalue()
        s.status = True
    except api.APIError as e:
        s.status = False
        st.error(str(e))
        return
    except OSError:
        st.error("The returned file is not a readable image.")
        return
    s.messages.append({"role": "assistant", "content": prompt, "time": now(), "image": {
        "bytes": raw, "format": fmt, "ext": "jpg" if fmt == "JPEG" else fmt.lower(),
        "original": f"{original[0]}×{original[1]}", "final": f"{w}×{h}"}})

st.logo(LOGO, size="large")
with st.sidebar:
    st.header("Free.ai Studio")
    st.button("New Chat", icon=":material/add:", on_click=reset, args=(True,), width="stretch", type="primary")
    st.radio("Navigate", VIEWS, key="view")
    status_box = st.empty()
    st.button("Clear Conversation", icon=":material/delete:", on_click=reset, args=(False,), width="stretch")

logo, title = st.columns([1, 9], vertical_alignment="center")
logo.image(LOGO, width=64)
title.title("Free.ai Studio")
title.caption("Your Personal Multimodal AI Workspace")
badge = st.empty()

if s.view == CHAT:
    if not s.messages and not s.started:
        st.subheader("What would you like to create today?")
        st.write("Chat with AI, generate stunning images, or simply speak to your assistant.")
        cards = [(":material/chat: AI Chat", "Ask questions and get intelligent answers.", CHAT, "Text"),
                 (":material/image: Image Studio", "Turn your ideas into images.", IMAGE, "Text"),
                 (":material/mic: Voice Assistant", "Speak naturally with your AI.", CHAT, "Voice")]
        for col, (name, desc, view, mode) in zip(st.columns(3), cards):
            with col.container(border=True):
                st.subheader(name)
                st.write(desc)
                st.button("Open", key=name, on_click=open_view, args=(view, mode), width="stretch")
    for i, m in enumerate(s.messages):
        show(i, m)
    st.segmented_control("Input method", ["Text", "Voice"], key="mode")
    if s.mode == "Voice":
        clip = st.audio_input("Record your message", key=f"mic{s.run}")
        if clip:
            data = clip.getvalue()
            digest = hashlib.md5(data).hexdigest()
            if digest != s.heard:
                s.heard = digest
                text = call("Transcribing…", api.transcribe, data)
                if text and respond(text):
                    st.rerun()
    else:
        text = st.chat_input("Message Free.ai Studio", key=f"text{s.run}")
        if text and respond(text):
            st.rerun()
elif s.view == IMAGE:
    name = st.selectbox("Image size", list(SIZES),
                        format_func=lambda n: f"{n}: {SIZES[n][0]}×{SIZES[n][1]} ({SIZES[n][2]})")
    prompt = st.text_area("Image prompt", placeholder="A quiet cabin at dusk")
    if st.button("Generate Image", type="primary", disabled=not prompt.strip()):
        make_image(prompt.strip(), name)
    for i in reversed(range(len(s.messages))):
        if "image" in s.messages[i]:
            show(i, s.messages[i])
            break
else:
    st.toggle("Speak replies aloud", key="speak")
    st.selectbox("Voice", ["af_heart", "af_bella", "am_adam", "bm_george"], key="voice")
    st.slider("Speed", 0.5, 2.0, step=0.1, key="speed")
    st.subheader("Text to speech")
    words = st.text_area("Text to speak", max_chars=2000)
    if st.button("Convert to speech", type="primary", disabled=not words.strip()):
        s.tts_audio = call("Creating voice…", api.speak, words.strip(), s.voice, s.speed)
    if s.get("tts_audio"):
        st.audio(s.tts_audio, format="audio/mp3")
        st.download_button("Download audio", s.tts_audio, "freeai_speech.mp3", "audio/mpeg")

if not api.key():
    label = ":red[● API key missing]"
elif s.status is False:
    label = ":red[● Last request failed]"
else:
    label = ":green[● Connected]" if s.status else ":gray[● Key loaded, not yet tested]"
badge.markdown(label)
status_box.markdown("API status  \n" + label)
