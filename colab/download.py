"""Downloads the EchoMimicV3 models into EM_DIR/models (about 25 GB, skipped if already there)."""
import glob, os
from huggingface_hub import snapshot_download

EM = os.environ["EM_DIR"]
WORK = os.path.dirname(EM)
M = f"{EM}/models"
os.makedirs(M, exist_ok=True)
print("Downloading models (first run only, about 25 GB)…", flush=True)
snapshot_download("alibaba-pai/Wan2.1-Fun-V1.1-1.3B-InP", local_dir=f"{M}/Wan2.1-Fun-V1.1-1.3B-InP")
snapshot_download("facebook/wav2vec2-base-960h", local_dir=f"{M}/wav2vec2-base-960h",
                  ignore_patterns=["*.h5", "*.msgpack", "*.ot"])
w = snapshot_download("BadToBest/EchoMimicV3", local_dir=f"{WORK}/echomimic_weights",
                      allow_patterns=["transformer/*", "*/transformer/*"])
cands = sorted(glob.glob(f"{w}/**/diffusion_pytorch_model.safetensors", recursive=True),
               key=lambda p: ("flash" in p.lower(), len(p)))
if not cands:
    raise SystemExit("EchoMimicV3 weights not found on Hugging Face. The repo layout may have changed.")
os.makedirs(f"{M}/transformer", exist_ok=True)
dst = f"{M}/transformer/diffusion_pytorch_model.safetensors"
if not os.path.exists(dst):
    os.symlink(cands[0], dst)
print("Models ready:", cands[0], flush=True)
