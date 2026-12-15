"""Free open-source avatar video maker (EchoMimicV3 + IndicF5 voice cloning + Kokoro TTS) with a simple web UI.

Started by colab/Avatar_video_maker.ipynb. It runs inside the EchoMimicV3 checkout (EM_DIR)
and serves a public Gradio link that works from any browser, including iPad Safari.
"""
import os, re, sys, subprocess, datetime, types

EM_DIR = os.environ["EM_DIR"]
OUT_DIR = os.environ.get("OUT_DIR", os.path.join(EM_DIR, "outputs"))

# Keep TensorFlow and JAX out entirely: nothing here needs them, and on Colab's Python 3.13
# they break if anything has downgraded numpy.
for _k in ("USE_TF", "TRANSFORMERS_NO_TF", "USE_JAX", "USE_FLAX"):
    os.environ.setdefault(_k, "0" if _k.startswith("USE_") else "1")


def _self_repair():
    """Undo known-bad installs (IndicF5 pins numpy<=1.26.4, which breaks numpy-2 builds of
    ml_dtypes/jax on Python 3.13), then restart this script once."""
    import importlib.metadata as md
    fixes = []
    try:
        if int(md.version("numpy").split(".")[0]) < 2:
            fixes.append("numpy>=2")
    except md.PackageNotFoundError:
        fixes.append("numpy>=2")
    if sys.version_info >= (3, 13):
        try:
            md.version("audioop-lts")  # pydub needs it on 3.13
        except md.PackageNotFoundError:
            fixes.append("audioop-lts")
    if fixes and not os.environ.get("AVATAR_REPAIRED"):
        print("Repairing packages:", ", ".join(fixes), flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", *fixes], check=False)
        os.environ["AVATAR_REPAIRED"] = "1"
        os.execv(sys.executable, [sys.executable, *sys.argv])


_self_repair()


def _install_face_finder():
    """EchoMimicV3 finds the face with retina-face, which needs TensorFlow.
    Swap in an OpenCV face finder with the same output format."""
    import cv2
    import numpy as np

    if hasattr(cv2, "CascadeClassifier"):  # OpenCV 4
        cascade = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))

        def find(img):
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            return [tuple(f) for f in cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(max(40, gray.shape[0] // 12),) * 2)]
    else:  # OpenCV 5 dropped Haar cascades; use the YuNet detector instead
        import urllib.request
        model = os.path.join(OUT_DIR, "face_detection_yunet_2023mar.onnx")
        if not os.path.exists(model):
            os.makedirs(OUT_DIR, exist_ok=True)
            urllib.request.urlretrieve("https://github.com/opencv/opencv_zoo/raw/main/models/"
                                       "face_detection_yunet/face_detection_yunet_2023mar.onnx", model)

        def find(img):
            h, w = img.shape[:2]
            det = cv2.FaceDetectorYN.create(model, "", (w, h), 0.7)
            _, faces = det.detect(img)
            return [] if faces is None else [tuple(int(v) for v in f[:4]) for f in faces]

    class RetinaFace:
        @staticmethod
        def detect_faces(img):
            faces = find(np.ascontiguousarray(img))
            if not faces:
                return {}
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            return {"face_1": {"facial_area": [int(x), int(y), int(x + w), int(y + h)], "score": 1.0}}

    mod = types.ModuleType("retinaface")
    mod.RetinaFace = RetinaFace
    sys.modules["retinaface"] = mod


_install_face_finder()

os.chdir(EM_DIR)
sys.path.insert(0, EM_DIR)
sys.argv = ["app_mm.py"]  # app_mm parses CLI args on import

print("Loading EchoMimicV3 models (a few minutes)…", flush=True)
import app_mm  # noqa: E402  loads the low-VRAM EchoMimicV3 pipeline

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import gradio as gr  # noqa: E402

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
VOICE_MODES = ["My voice: Malayalam (clone)", "AI voice: English (Kokoro)"]
_tts = {}
_indic = None


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_script(text):
    lines = [re.sub(r"\[\w+\]\s*", "", l).strip() for l in (text or "").splitlines()]
    return " ".join(l for l in lines if l)


def speak(text, voice, speed):
    """English AI voice: Kokoro 82M through kokoro-onnx."""
    try:
        from kokoro_onnx import Kokoro
    except ImportError:
        raise gr.Error("The English AI voice didn't install on this Colab. Use your cloned voice or upload a recording.")
    ko = os.path.join(os.path.dirname(EM_DIR), "kokoro")
    if "k" not in _tts:
        try:
            _tts["k"] = Kokoro(f"{ko}/kokoro-v1.0.onnx", f"{ko}/voices-v1.0.bin")
        except Exception as e:
            raise gr.Error(f"Could not load the English AI voice ({str(e)[:120]}).")
    code = VOICES[voice]
    samples, sr = _tts["k"].create(text, voice=code, speed=speed, lang="en-us" if code[0] == "a" else "en-gb")
    path = os.path.join(OUT_DIR, f"voice_{stamp()}.wav")
    sf.write(path, samples, sr)
    return path


def free_gpu():
    import gc, torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def clone_malayalam(text, sample, sample_text):
    """Speak `text` in the voice of `sample` with AI4Bharat IndicF5 (MIT, gated on Hugging Face)."""
    global _indic
    if not sample:
        raise gr.Error("Upload a 6-15 second voice sample of yourself speaking Malayalam.")
    if not (sample_text or "").strip():
        raise gr.Error("Type exactly what you say in the voice sample. The cloner needs it.")
    if _indic is None:
        try:
            from transformers import AutoModel
            _indic = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True,
                                               token=os.environ.get("HF_TOKEN") or None)
        except Exception as e:
            raise gr.Error("Could not load IndicF5. Accept its terms at huggingface.co/ai4bharat/IndicF5 "
                           f"and add your token as the HF_TOKEN Colab secret. ({str(e)[:120]})")
    # Keep the reference short; F5 models work best with 6-15 s prompts.
    ref = os.path.join(OUT_DIR, f"ref_{stamp()}.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", sample, "-t", "15", "-ac", "1", "-ar", "24000", ref], check=True)
    audio = _indic(text, ref_audio_path=ref, ref_text=sample_text.strip())
    audio = np.asarray(audio)
    if audio.dtype == np.int16:
        audio = audio.astype(np.float32) / 32768.0
    path = os.path.join(OUT_DIR, f"voice_{stamp()}.wav")
    sf.write(path, audio.astype(np.float32), 24000)
    free_gpu()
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


def make_video(image, script, mode, sample, sample_text, own_voice, voice, speed, name, subtitle, quality,
               progress=gr.Progress(track_tqdm=True)):
    if not image:
        raise gr.Error("Add a photo first: a clear, front-facing face works best.")
    if own_voice:
        audio = own_voice
    else:
        text = clean_script(script)
        if not text:
            raise gr.Error("Type a script, or upload your own voice recording.")
        progress(0.02, desc="Making the voice")
        if mode.startswith("My voice"):
            audio = clone_malayalam(text, sample, sample_text)
        else:
            audio = speak(text, voice, speed)
    seconds = sf.info(audio).duration
    if seconds > MAX_SECONDS:
        raise gr.Error(f"The audio is {seconds:.0f} s. Keep it under {MAX_SECONDS} s on a free GPU, and make longer videos in parts.")
    app_mm.config.sample_size = [512, 512] if quality.startswith("Fast") else [768, 768]
    progress(0.05, desc="Animating the avatar (several minutes)")
    if not app_mm.get_mask_coord(image):
        raise gr.Error("No face found in this photo. Use a clear, front-facing photo of a face.")
    try:
        video, _ = app_mm.generate(image, audio, "A person is talking to the camera.", NEG, 81, 4.5, 2.5, 43)
    except Exception as e:  # face detection or out-of-memory
        msg = str(e)
        if "out of memory" in msg.lower():
            raise gr.Error("The GPU ran out of memory. Choose Fast quality or a shorter script.")
        raise gr.Error(f"Could not animate this photo ({msg[:160]}). Use a clear, front-facing face.")
    return add_name(video, name, subtitle)


with gr.Blocks(title="Avatar video maker") as demo:
    gr.Markdown("## Avatar video maker\nPhoto + script → talking video. Free and open source (EchoMimicV3 + IndicF5 voice cloning + Kokoro).")
    with gr.Row():
        with gr.Column():
            image = gr.Image(label="Avatar photo (front-facing face)", type="filepath", sources=["upload"], height=320)
            script = gr.Textbox(label="Script", lines=6,
                                placeholder="Type the script in Malayalam for your cloned voice, or in English for the AI voice.")
            mode = gr.Radio(VOICE_MODES, value=VOICE_MODES[0], label="Voice")
            with gr.Group():
                sample = gr.Audio(label="Your voice sample (6-15 s of you speaking Malayalam)",
                                  type="filepath", sources=["upload"])
                sample_text = gr.Textbox(label="Exactly what you say in the sample (Malayalam)", lines=2)
            with gr.Row():
                voice = gr.Dropdown(list(VOICES), value="Michael (US male)", label="English AI voice")
                speed = gr.Slider(0.8, 1.2, value=1.0, step=0.05, label="AI voice speed")
            own_voice = gr.Audio(label="Or upload a finished recording of the whole script (skips voice generation)",
                                 type="filepath", sources=["upload"])
            with gr.Row():
                name = gr.Textbox(label="Name on screen", placeholder="Your name")
                subtitle = gr.Textbox(label="Line under the name (optional)")
            quality = gr.Radio(["Fast (512 px)", "High (768 px, slower)"], value="Fast (512 px)", label="Quality")
            go = gr.Button("Make video", variant="primary")
        with gr.Column():
            result = gr.Video(label="Your video (tap the download icon to save it to Files)", interactive=False)
            gr.Markdown(f"Keep scripts under {MAX_SECONDS} seconds. On a free GPU, expect each video to take many minutes. Keep this tab open while it works.")
    go.click(make_video, [image, script, mode, sample, sample_text, own_voice, voice, speed, name, subtitle, quality], result)

if __name__ == "__main__":
    demo.queue(max_size=4).launch(share=True, show_error=True, allowed_paths=[OUT_DIR])
