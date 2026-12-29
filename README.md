# Avatar

Tools for making presenter videos with an AI avatar.

| Part | What it does |
|------|--------------|
| `studio/` | **Lumo studio**, an original 3D presenter (Three.js). Claude writes a script, Lumo performs it with lip-sync and captions, and the page records a 16:9 or 9:16 video. Live version: https://claude.ai/artifact/WJJ4hccw2VW9r86JhooGiH |
| `colab/` | **Free open-source video maker** (recommended). Photo + script → talking video with your name on screen, using EchoMimicV3 and Kokoro voices on a free Google Colab GPU. Works from an iPad. |
| `heygen/` | Optional paid alternative: **HeyGen video generation** through the HeyGen v3 API: script file in, finished 1080p MP4 out, using a HeyGen avatar (a stock one or your own digital twin) and voice. |
| `scripts/` | Video scripts. Lumo's `[mood]` tags are stripped automatically for HeyGen. |

## Lip-sync video maker (best quality, free)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/naifadvmarakkar-pixel/Avatar/blob/main/colab/Lip_sync_video_maker.ipynb)

Film yourself once talking to the camera, then turn any voice recording (your own, or your cloned voice from ElevenLabs) into a video of you saying it. Only the mouth is redrawn with [LatentSync 1.5](https://github.com/bytedance/LatentSync) (ByteDance, OpenRAIL++ license), so the face, body and background stay real. Runs on Colab's free T4 GPU, in 1080p or 4K for short clips.

## Free video maker (iPad friendly)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/naifadvmarakkar-pixel/Avatar/blob/main/colab/Avatar_video_maker.ipynb)

1. Tap **Open in Colab** and sign in with a Google account.
2. **Runtime → Change runtime type → T4 GPU**, then tap ▶ on the single cell.
3. Tap the `gradio.live` link that appears, upload a photo, type a script (or upload your own voice), and tap **Make video**.
4. Tap the download icon on the video to save the MP4.

| Piece | Project | License |
|-------|---------|---------|
| Face animation | [EchoMimicV3](https://github.com/antgroup/echomimic_v3) (Ant Group, 1.3B, low-VRAM mode) | Apache 2.0 |
| Your own voice (Malayalam clone) | [IndicF5](https://huggingface.co/ai4bharat/IndicF5) (AI4Bharat). Gated: accept its terms and use a free Hugging Face token | MIT |
| Backup English AI voice | [Kokoro 82M](https://github.com/hexgrad/kokoro) | Apache 2.0 |

Your face photo and voice sample are uploaded in the app each time. They are never stored in this repo, which is public.

Needs a clear, front-facing human face; faceless cartoons such as Lumo won't animate. If free Colab runs out of RAM, the same notebook runs on Kaggle's free GPUs (see the notes at the end of the notebook).

## HeyGen setup (optional, paid)

1. Get an API key at https://app.heygen.com/settings/api. API usage is billed separately from the HeyGen web plan; see https://www.heygen.com/api-pricing.
2. `cp .env.example .env` and paste the key into `HEYGEN_API_KEY`. `.env` is git-ignored, so never commit the key.
3. Find your avatar and voice:
   ```bash
   npm run avatars   # use a look's "id" as HEYGEN_AVATAR_ID
   npm run voices    # use a voice id as HEYGEN_VOICE_ID
   ```
4. Make a video (Node 20.6 or newer, no installs needed):
   ```bash
   npm run video -- scripts/sample.txt                        # 16:9 for YouTube
   npm run video -- scripts/sample.txt --aspect 9:16 --captions   # Shorts / Reels
   ```
   The script polls until rendering finishes and saves the MP4 to `out/`.

### Official HeyGen tools from GitHub

- [heygen-com/heygen-cli](https://github.com/heygen-com/heygen-cli): the official command-line tool (`heygen video-agent create --prompt "..." --wait`). It covers everything in the API, including voice cloning and translation.
- [heygen-com/skills](https://github.com/heygen-com/skills): HeyGen's agent skills for Claude Code, for creating your avatar and videos from a conversation.

## Studio

Open `studio/index.html` through a local server (`npm run studio`), or use the live link above. Talking to Claude, the Claude voice and saving files only work in the claude.ai version. Locally, the 3D presenter, captions, voiceover upload and recording all work.
