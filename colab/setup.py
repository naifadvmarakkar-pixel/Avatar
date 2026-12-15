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
sh(f"grep -viE '^(torch|tensorflow|retina-face|gradio|numpy|transformers)' {EM}/requirements.txt > /tmp/req.txt")
sh("pip install -q -r /tmp/req.txt 'retina-face==0.0.17' tf-keras 'gradio>=4.44,<6' "
   "'transformers>=4.46.2,<4.50' soundfile huggingface_hub")
try:
    import tensorflow  # noqa: F401  retina-face (face finder) needs it
except ImportError:
    sh("pip install -q tensorflow")
# Optional voices: each may not support Colab's Python version yet.
sh("pip install -q git+https://github.com/ai4bharat/IndicF5.git 'transformers>=4.46.2,<4.50'", optional=True)
# English AI voice: Kokoro via kokoro-onnx (works on Python 3.13, unlike the kokoro package).
KO = os.path.join(os.path.dirname(EM), "kokoro")
if sh("pip install -q 'kokoro-onnx>=0.4'", optional=True):
    os.makedirs(KO, exist_ok=True)
    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
    for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if not os.path.exists(f"{KO}/{f}"):
            sh(f"curl -sSfL -o {KO}/{f} {base}/{f}", optional=True)
print("Packages ready.", flush=True)
