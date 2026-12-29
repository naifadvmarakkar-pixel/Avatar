"""One-time setup for the lip-sync video maker (LatentSync 1.5) on Colab or Kaggle.

Colab runs a newer Python than LatentSync supports, so this builds a separate
Python 3.10 environment with uv and installs LatentSync's pinned packages there.
"""
import os, subprocess, sys, shutil

WORK = os.environ.get("WORK", "/content")
LS = os.environ.get("LS_DIR", f"{WORK}/LatentSync")
ENV = os.environ.get("LS_ENV", f"{WORK}/lsenv")
PY = f"{ENV}/bin/python"


def sh(cmd, **kw):
    print("$", cmd if isinstance(cmd, str) else " ".join(cmd), flush=True)
    p = subprocess.Popen(cmd, shell=isinstance(cmd, str), stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1, **kw)
    tail = []
    for line in p.stdout:
        tail = (tail + [line])[-40:]
        if not line.startswith(("  Downloading", "  Building", "Collecting", "   ")):
            print(line, end="", flush=True)
    if p.wait():
        print("".join(tail))
        raise SystemExit(f"Step failed: {cmd}")


print("Installing system tools…", flush=True)
sh("apt-get -qq update && apt-get -qq install -y ffmpeg libgl1 > /dev/null")

if not os.path.isdir(LS):
    sh(["git", "clone", "-q", "--depth", "1", "https://github.com/bytedance/LatentSync", LS])

# T4 GPUs (compute 7.5) handle float16 well; LatentSync only enables it on 8.0+.
# float16 roughly halves memory and time.
inf = f"{LS}/scripts/inference.py"
src = open(inf).read()
if "get_device_capability()[0] > 7" in src:
    open(inf, "w").write(src.replace("get_device_capability()[0] > 7", "get_device_capability()[0] >= 7"))

if not os.path.exists(f"{ENV}/.ready"):
    print("Building the Python 3.10 environment (about 5 minutes)…", flush=True)
    sh([sys.executable, "-m", "pip", "install", "-q", "uv"])
    sh(["uv", "venv", "-q", "--python", "3.10", ENV])
    # gradio in LatentSync's list is only for its own demo; ours is pinned below.
    reqs = [l for l in open(f"{LS}/requirements.txt").read().splitlines() if not l.startswith("gradio")]
    open(f"{WORK}/ls_requirements.txt", "w").write("\n".join(reqs) + "\n")
    sh(["uv", "pip", "install", "-q", "--python", PY, "-r", f"{WORK}/ls_requirements.txt",
        "--index-strategy", "unsafe-best-match"])
    sh(["uv", "pip", "install", "-q", "--python", PY, "gradio>=4.44,<6", "huggingface_hub[cli]==0.30.2"])
    open(f"{ENV}/.ready", "w").write("ok")

print("Downloading LatentSync 1.5 weights…", flush=True)
code = (
    "from huggingface_hub import hf_hub_download as d\n"
    f"for f in ['latentsync_unet.pt','whisper/tiny.pt']: d('ByteDance/LatentSync-1.5', f, local_dir='{LS}/checkpoints')\n"
    "from huggingface_hub import snapshot_download as s\n"
    "s('stabilityai/sd-vae-ft-mse')\n"
)
sh([PY, "-c", code])

print("Checking the environment…", flush=True)
sh([PY, "-c", "import torch, insightface, onnxruntime, diffusers, decord, mediapipe, gradio;"
    "print('torch', torch.__version__, 'GPU:', torch.cuda.is_available());"
    "print('onnxruntime providers:', onnxruntime.get_available_providers())"])
print("Setup OK.", flush=True)
