"""Lip-sync video maker: your real video + any voice recording -> you saying it.

Runs inside the Python 3.10 environment made by lipsync_setup.py.
Long audio is processed in chunks so free Colab's RAM is enough.
"""
import os, subprocess, json, shutil, time, uuid
import gradio as gr

WORK = os.environ.get("WORK", "/content")
LS = os.environ.get("LS_DIR", f"{WORK}/LatentSync")
OUT = os.environ.get("OUT_DIR", f"{WORK}/videos")
PY = os.environ.get("LS_PY", f"{WORK}/lsenv/bin/python")
os.makedirs(OUT, exist_ok=True)

QUALITY = {
    "1080p (recommended)": (1080, 20),  # short side in pixels, seconds per chunk
    "4K (slow, keep audio under 1 minute)": (2160, 6),
}


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise gr.Error((r.stderr or r.stdout)[-1500:])
    return r.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path])
    return float(json.loads(out)["format"]["duration"])


def make(video, audio, quality, steps, progress=gr.Progress()):
    if not video:
        raise gr.Error("Upload your base video (you talking to the camera).")
    if not audio:
        raise gr.Error("Upload or record the voice you want the video to say.")
    short, chunk = QUALITY[quality]
    job = f"{WORK}/jobs/{uuid.uuid4().hex[:8]}"
    os.makedirs(job, exist_ok=True)
    t0 = time.time()

    progress(0.02, desc="Preparing your video")
    # 25 fps (what LatentSync expects), short side scaled to the chosen size, no audio.
    scale = f"scale='if(lt(iw,ih),{short},-2)':'if(lt(iw,ih),-2,{short})':flags=lanczos"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-an", "-vf", f"fps=25,{scale}",
         "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", f"{job}/fwd.mp4"])
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", audio, "-ac", "1", "-ar", "48000", f"{job}/voice.wav"])
    vlen, alen = duration(f"{job}/fwd.mp4"), duration(f"{job}/voice.wav")
    if alen > 300:
        raise gr.Error("Keep the voice under 5 minutes per video.")

    # Loop the base video forward-backward until it is as long as the voice, so cuts don't jump.
    if vlen < alen + 1:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{job}/fwd.mp4", "-vf", "reverse",
             "-c:v", "libx264", "-crf", "14", "-preset", "fast", f"{job}/rev.mp4"])
        n = int(alen // (2 * vlen)) + 1
        with open(f"{job}/loop.txt", "w") as f:
            f.write("".join(f"file 'fwd.mp4'\nfile 'rev.mp4'\n" for _ in range(n)))
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{job}/loop.txt",
             "-c", "copy", f"{job}/base.mp4"])
    else:
        shutil.copy(f"{job}/fwd.mp4", f"{job}/base.mp4")

    parts = []
    starts = [s for s in range(0, int(alen + 0.999), chunk) if alen - s > 0.3]
    for i, s in enumerate(starts):
        d = min(chunk, alen - s)
        progress(0.05 + 0.9 * i / len(starts), desc=f"Lip-syncing part {i + 1} of {len(starts)}")
        v, a, o = f"{job}/v{i}.mp4", f"{job}/a{i}.wav", f"{job}/o{i}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(s), "-t", str(d), "-i", f"{job}/base.mp4",
             "-c:v", "libx264", "-crf", "14", "-preset", "fast", v])
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(s), "-t", str(d), "-i", f"{job}/voice.wav",
             "-ar", "16000", a])
        run([PY, "-m", "scripts.inference",
             "--unet_config_path", "configs/unet/stage2.yaml",
             "--inference_ckpt_path", "checkpoints/latentsync_unet.pt",
             "--inference_steps", str(int(steps)), "--guidance_scale", "1.5", "--enable_deepcache",
             "--video_path", v, "--audio_path", a, "--video_out_path", o, "--temp_dir", f"{job}/tmp{i}"], cwd=LS)
        parts.append(o)

    progress(0.97, desc="Joining and adding your voice")
    with open(f"{job}/parts.txt", "w") as f:
        f.write("".join(f"file '{p}'\n" for p in parts))
    final = f"{OUT}/lipsync_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{job}/parts.txt",
         "-i", f"{job}/voice.wav", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "16",
         "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", final])
    shutil.rmtree(job, ignore_errors=True)
    mins = (time.time() - t0) / 60
    return final, f"Done in {mins:.1f} minutes. Tap the download icon on the video to save it."


with gr.Blocks(title="Lip-sync video maker") as demo:
    gr.Markdown("## Lip-sync video maker\nYour real video + any voice recording → a video of you saying it.")
    with gr.Row():
        with gr.Column():
            video = gr.Video(label="1. Your base video (you talking to the camera, face clearly visible)")
            audio = gr.Audio(label="2. The voice to say (your recording or ElevenLabs file)", type="filepath",
                             sources=["upload", "microphone"])
            quality = gr.Radio(list(QUALITY), value="1080p (recommended)", label="3. Quality")
            steps = gr.Slider(10, 40, value=20, step=5, label="Detail (higher = sharper mouth, slower)")
            btn = gr.Button("Make video", variant="primary")
        with gr.Column():
            out = gr.Video(label="Result")
            info = gr.Markdown()
    btn.click(make, [video, audio, quality, steps], [out, info])

if __name__ == "__main__":
    demo.queue().launch(share=True, allowed_paths=[OUT], show_error=True)
