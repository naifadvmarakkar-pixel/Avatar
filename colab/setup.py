"""Installs everything the Colab/Kaggle video maker needs. Kept in the repo so fixes
reach the notebook without re-opening it: the notebook pulls this repo, then runs this file."""
import os, subprocess, sys

EM = os.environ["EM_DIR"]


def sh(cmd, optional=False):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        print("\n".join((r.stdout + r.stderr).strip().splitlines()[-40:]), flush=True)
        if optional:
            print("^ Optional step failed; continuing without it.\n", flush=True)
            return False
        sys.exit(f"Step failed: {cmd}\nSend a screenshot of the lines above.")
    return True


print("Python", sys.version.split()[0], flush=True)
if not os.path.isdir(EM):
    sh(f"git clone --depth 1 https://github.com/antgroup/echomimic_v3 {EM}")
sh("apt-get -qq update && apt-get -qq install -y espeak-ng ffmpeg fonts-dejavu-core > /dev/null")
# Core (face animation). Use Colab's own torch, numpy and TensorFlow; skip the repo's old pins.
sh(f"grep -viE '^(torch|tensorflow|retina-face|gradio|numpy|transformers|opencv-python)' {EM}/requirements.txt > /tmp/req.txt")
sh("pip install -q -r /tmp/req.txt 'opencv-python<5' 'opencv-python-headless<5' 'gradio>=4.44,<6' 'transformers>=4.46.2,<4.50' soundfile huggingface_hub")
# No TensorFlow needed: the app uses an OpenCV face finder instead of retina-face.
# Optional voices: each may not support Colab's Python version yet.
# IndicF5 pins numpy<=1.26.4, which breaks Colab's numpy-2 packages on Python 3.13, so install
# its dependencies ourselves (without that pin) and the package itself with --no-deps.
if sh("pip install -q accelerate cached_path click datasets 'ema_pytorch>=0.5.2' 'hydra-core>=1.3.0' jieba "
      "librosa matplotlib pydub audioop-lts pypinyin safetensors soundfile tomli torchdiffeq "
      "transformers_stream_generator vocos wandb 'x_transformers>=1.31.14'", optional=True):
    sh("pip install -q --no-deps git+https://github.com/ai4bharat/IndicF5.git", optional=True)
# English AI voice: Kokoro via kokoro-onnx (works on Python 3.13, unlike the kokoro package).
KO = os.path.join(os.path.dirname(EM), "kokoro")
if sh("pip install -q 'kokoro-onnx>=0.4'", optional=True):
    os.makedirs(KO, exist_ok=True)
    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
    for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if not os.path.exists(f"{KO}/{f}"):
            sh(f"curl -sSfL -o {KO}/{f} {base}/{f}", optional=True)
# Repair anything an earlier run downgraded.
sh("pip install -q 'numpy>=2' 'opencv-python<5' 'opencv-python-headless<5' 'transformers>=4.46.2,<4.50'")
print("Packages ready.", flush=True)
