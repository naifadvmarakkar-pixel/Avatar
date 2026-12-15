// Turn a script file into a HeyGen avatar video (HeyGen API v3).
// Usage:
//   npm run video -- scripts/sample.txt [--aspect 16:9|9:16|1:1] [--title "My video"] [--captions]
//   npm run avatars    list your avatar looks (ids to use as HEYGEN_AVATAR_ID)
//   npm run voices     list voices (ids to use as HEYGEN_VOICE_ID)
// Docs: https://developers.heygen.com/generate-avatar-video
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { basename, extname, join } from 'node:path';

const API = 'https://api.heygen.com';
const KEY = process.env.HEYGEN_API_KEY;
const args = process.argv.slice(2);
const flag = (name) => args.includes(name);
const opt = (name, def) => { const i = args.indexOf(name); return i >= 0 && args[i + 1] ? args[i + 1] : def; };

function die(msg) { console.error(msg); process.exit(1); }
if (!KEY) die('Missing HEYGEN_API_KEY. Copy .env.example to .env and add your key from https://app.heygen.com/settings/api');

async function api(path, init = {}) {
  const res = await fetch(API + path, {
    ...init,
    headers: { 'x-api-key': KEY, 'content-type': 'application/json', accept: 'application/json', ...(init.headers || {}) },
  });
  const text = await res.text();
  let body; try { body = JSON.parse(text); } catch { body = { raw: text }; }
  if (!res.ok) die(`HeyGen ${init.method || 'GET'} ${path} failed (${res.status}): ${JSON.stringify(body.error || body)}`);
  return body;
}

// Lumo studio scripts use [mood] tags; HeyGen reads plain text, so strip them.
const cleanScript = (s) => s.split(/\n+/).map((l) => l.replace(/\[\w+\]\s*/g, '').trim()).filter(Boolean).join(' ');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

if (flag('--list-avatars')) {
  const own = await api('/v3/avatars/looks?ownership=private');
  console.log(JSON.stringify(own.data ?? own, null, 2));
  process.exit(0);
}
if (flag('--list-voices')) {
  const v = await api('/v3/models/audio/voices');
  console.log(JSON.stringify(v.data ?? v, null, 2));
  process.exit(0);
}

const file = args.find((a) => !a.startsWith('--') && !['--aspect', '--title'].includes(args[args.indexOf(a) - 1]));
if (!file) die('Give a script file, e.g. npm run video -- scripts/sample.txt');
const avatarId = process.env.HEYGEN_AVATAR_ID, voiceId = process.env.HEYGEN_VOICE_ID;
if (!avatarId || !voiceId) die('Set HEYGEN_AVATAR_ID and HEYGEN_VOICE_ID in .env (see npm run avatars / npm run voices).');

const script = cleanScript(await readFile(file, 'utf8'));
const title = opt('--title', basename(file, extname(file)));
const body = {
  type: 'avatar',
  avatar_id: avatarId,
  voice_id: voiceId,
  script,
  title,
  aspect_ratio: opt('--aspect', '16:9'),
  resolution: '1080p',
  ...(flag('--captions') ? { caption: { file_format: 'srt' } } : {}),
};

console.log(`Creating "${title}" (${script.split(/\s+/).length} words, ${body.aspect_ratio})…`);
const created = await api('/v3/videos', { method: 'POST', body: JSON.stringify(body) });
const id = created.data?.video_id;
if (!id) die('No video_id in response: ' + JSON.stringify(created));
console.log('Video id:', id);

let v;
for (let wait = 10_000, t0 = Date.now(); ; wait = Math.min(wait * 1.5, 60_000)) {
  await sleep(wait);
  v = (await api(`/v3/videos/${id}`)).data;
  console.log(`  ${v.status} after ${Math.round((Date.now() - t0) / 1000)}s`);
  if (v.status === 'completed') break;
  if (v.status === 'failed') die(`Render failed: ${v.failure_code || ''} ${v.failure_message || ''}`);
  if (Date.now() - t0 > 30 * 60_000) die(`Still rendering after 30 min. Check later with video id ${id}.`);
}

await mkdir('out', { recursive: true });
const url = v.captioned_video_url || v.video_url;
const res = await fetch(url);
if (!res.ok) die(`Download failed (${res.status}). The link may have expired; re-run GET /v3/videos/${id}.`);
const dest = join('out', `${title.replace(/[^\w-]+/g, '-')}.mp4`);
await writeFile(dest, Buffer.from(await res.arrayBuffer()));
console.log(`Saved ${dest}`);
