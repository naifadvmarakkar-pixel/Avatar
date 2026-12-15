"""Free open-source avatar video maker (EchoMimicV3 + Kokoro TTS) with a simple web UI.

Started by colab/Avatar_video_maker.ipynb. It runs inside the EchoMimicV3 checkout (EM_DIR)
and serves a public Gradio link that works from any browser, including iPad Safari.
"""
import os, re, sys, subprocess, datetime

EM_DIR = os.environ["EM_DIR"]
OUT_DIR = os.environ.get("OUT_DIR", os.path.join(EM_DIR, "outputs"))
os.chdir(EM_DIR)
sys.path.insert(0, EM_DIR)
sys.argv = ["app_mm.py"]  # app_mm parses CLI args on import

print("Loading EchoMimicV3 models (a few minutes)…", flush=True)
import app_mm  # noqa: E402  loads the low-VRAM EchoMimicV3 pipeline

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import gradio as gr  # noqa: E402
from kokoro import KPipeline  # noqa: E402

os.makedirs(OUT_DIR, exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NEG = ("Gesture is bad. Gesture is unclear. Strange and twisted hands. Bad hands. Bad fingers. "
       "Unclear and blurry hands. Fast hand waving, twitching fingers, exaggerated gestures, repetitive mechanical motion.")
VOICES = {
    "Michael (US male)": "am_michael", "Adam (US male)": "am_adam", "Fenrir (US male)": "am_fenrir",
    "George (UK male)": "bm_george", "Lewis (UK male)": "bm_lewis",
    "Heart (US female)": "af_heart", "Bella (US female)": "af_bella", "Emma (UK female)": "bf_emma",
}
MAX_SECONDS = 60
_tts = {}


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_script(text):
    lines = [re.sub(r"\[\w+\]\s*", "", l).strip() for l in (text or "").splitlines()]
    return " ".join(l for l in lines if l)


def speak(text, voice, speed):
    code = VOICES[voice]
    pipe = _tts.get(code[0]) or _tts.setdefault(code[0], KPipeline(lang_code=code[0]))
    parts = []
    for _, _, audio in pipe(text, voice=code, speed=speed):
        parts.append(audio.numpy() if hasattr(audio, "numpy") else np.asarray(audio))
    if not parts:
        raise gr.Error("The voice engine returned no audio. Check the script text.")
    path = os.path.join(OUT_DIR, f"voice_{stamp()}.wav")
    sf.write(path, np.concatenate(parts), 24000)
    return path


def add_name(video, name, subtitle):
    """Burn a simple name banner into the lower-left corner with ffmpeg."""
    if not name.strip():
        return video
    tmp = os.path.join(OUT_DIR, "banner")
    os.makedirs(tmp, exist_ok=True)
    with open(f"{tmp}/name.txt", "w") as f:
        f.write(name.strip())
    with open(f"{tmp}/sub.txt", "w") as f:
        f.write(subtitle.strip())
    has_sub = bool(subtitle.strip())
    box_h = "ih*0.15" if has_sub else "ih*0.10"
    vf = [f"drawbox=x=iw*0.04:y=ih*0.80:w=iw*0.62:h={box_h}:color=black@0.62:t=fill",
          f"drawtext=fontfile={FONT}:textfile={tmp}/name.txt:fontcolor=white:fontsize=h*0.055:x=w*0.065:y=h*0.815"]
    if has_sub:
        vf.append(f"drawtext=fontfile={FONT}:textfile={tmp}/sub.txt:fontcolor=0xffd2c2:fontsize=h*0.032:x=w*0.065:y=h*0.885")
    out = video.replace(".mp4", "_named.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", ",".join(vf),
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", out], check=True)
    return out


def make_video(image, script, own_voice, voice, speed, name, subtitle, quality, progress=gr.Progress(track_tqdm=True)):
    if not image:
        raise gr.Error("Add a photo first: a clear, front-facing face works best.")
    if own_voice:
        audio = own_voice
    else:
        text = clean_script(script)
        if not text:
            raise gr.Error("Type a script, or upload your own voice recording.")
        progress(0.02, desc="Making the voice")
        audio = speak(text, voice, speed)
    seconds = sf.info(audio).duration
    if seconds > MAX_SECONDS:
        raise gr.Error(f"The audio is {seconds:.0f} s. Keep it under {MAX_SECONDS} s on a free GPU, and make longer videos in parts.")
    app_mm.config.sample_size = [512, 512] if quality.startswith("Fast") else [768, 768]
    progress(0.05, desc="Animating the avatar (several minutes)")
    try:
        video, _ = app_mm.generate(image, audio, "A person is talking to the camera.", NEG, 81, 4.5, 2.5, 43)
    except Exception as e:  # face detection or out-of-memory
        msg = str(e)
        if "out of memory" in msg.lower():
            raise gr.Error("The GPU ran out of memory. Choose Fast quality or a shorter script.")
        raise gr.Error(f"Could not animate this photo ({msg[:160]}). Use a clear, front-facing face.")
    return add_name(video, name, subtitle)


with gr.Blocks(title="Avatar video maker") as demo:
    gr.Markdown("## Avatar video maker\nPhoto + script → talking video. Free and open source (EchoMimicV3 + Kokoro).")
    with gr.Row():
        with gr.Column():
            image = gr.Image(label="Avatar photo (front-facing face)", type="filepath", sources=["upload"], height=320)
            script = gr.Textbox(label="Script", lines=6,
                                placeholder="Hi everyone, welcome back to the channel! Today I'll show you…")
            with gr.Row():
                voice = gr.Dropdown(list(VOICES), value="Michael (US male)", label="AI voice")
                speed = gr.Slider(0.8, 1.2, value=1.0, step=0.05, label="Voice speed")
            own_voice = gr.Audio(label="Or upload your own voice recording (replaces the AI voice)",
                                 type="filepath", sources=["upload"])
            with gr.Row():
                name = gr.Textbox(label="Name on screen", placeholder="Your name")
                subtitle = gr.Textbox(label="Line under the name (optional)")
            quality = gr.Radio(["Fast (512 px)", "High (768 px, slower)"], value="Fast (512 px)", label="Quality")
            go = gr.Button("Make video", variant="primary")
        with gr.Column():
            result = gr.Video(label="Your video (tap the download icon to save it to Files)", interactive=False)
            gr.Markdown(f"Keep scripts under {MAX_SECONDS} seconds. On a free GPU, expect each video to take many minutes. Keep this tab open while it works.")
    go.click(make_video, [image, script, own_voice, voice, speed, name, subtitle, quality], result)

if __name__ == "__main__":
    demo.queue(max_size=4).launch(share=True, show_error=True, allowed_paths=[OUT_DIR])
