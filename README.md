# Reels Factory

A local system that writes, voices, renders, checks and publishes Instagram Reels starring **Ahana Vey**, an original, openly AI character. No paid service is used or connected.

## Install (Mac)

You need [Homebrew](https://brew.sh) and 15 GB of free disk space.

```bash
cd reels-factory
./scripts/install_mac.sh
./scripts/start.sh
```

The installer checks disk space, asks before installing anything with Homebrew, verifies model checksums, loads the n8n workflows and renders three private test videos. n8n asks you to create a local owner login the first time you open it; that account stays on your Mac.

| | |
|---|---|
| Start | `./scripts/start.sh` |
| Stop | `./scripts/stop.sh` |
| Restart | `./scripts/restart.sh` |
| Start at login | `./scripts/autostart.sh on` (or `off`) |
| Dashboard | http://127.0.0.1:8787 |
| n8n | http://127.0.0.1:5678 |
| What is missing? | `./factoryctl doctor` |
| Your hardware and the recommended mode | `./factoryctl audit` |

## Go live

1. Follow `docs/INSTAGRAM_SETUP.md` to get a token. Only you can do this part.
2. Put the influencer's username in `config/config.yaml` under `brand.handle_expected`.
3. `./factoryctl instagram connect`, then paste the token. It goes into the macOS Keychain.
4. Watch the three test videos on the dashboard.
5. Optional: `./factoryctl post-tests` puts the three test videos first in the queue.
6. `./factoryctl go-live`

To stop posting, press **Pause** on the dashboard or run `./factoryctl pause`. A Reel already sent to Instagram cannot be recalled.

## Two looks

| | Illustrated (default) | Photoreal |
|---|---|---|
| Face | Drawn from fixed measurements, identical every time | AI pictures compared with your locked face; mismatches are rejected and remade |
| Lip movement | Follows the voice | No lip-sync. Voiceover over AI stills and short AI motion clips |
| Needs | Any Mac | Apple Silicon, 16 GB minimum, 24 GB or more advised, tens of GB of downloads |

Photoreal setup: `./scripts/install_photoreal.sh`. It shows the exact download size and asks first. The system never switches looks by itself, and photoreal needs its own three passing tests before it can publish.

## How it runs

n8n starts every stage; the Python service does the work.

| Workflow | When (IST) | Stages |
|---|---|---|
| Produce daily | 02:17 | Research, ideas, scripts, quality check, identity check, render, voice, subtitles, edit, QA |
| Publish when a slot is due | Every 10 min | Checks the schedule, posts at most one Reel |
| Daily maintenance | 01:41 | Checks the connection, removes old published videos |
| Record workflow errors | On failure | Shows n8n errors on the dashboard |

Your Mac must be on and awake. If it was asleep at a slot, the Reel still goes out within 3 hours; after that the slot is skipped. Slots, daily limit and time zone are in `config/config.yaml`. Changes to slots apply at once; if you change the port, also change it in the four n8n workflows.

## Why it cannot post twice

- A Reel's ID comes from its script, so the same script cannot be stored twice.
- One lock lets only one publish run at a time, and each slot can be used once.
- The intention to publish is saved before the request is sent. If the answer is lost, the Reel is marked **Checking with Instagram** and nothing else is posted until Instagram's own records settle it.

## Files

| Path | Contents |
|---|---|
| `config/config.yaml` | All settings. Personal overrides go in `config/local.yaml` |
| `identity/profile.json` | Who Ahana is: face, voice, personality, rules |
| `identity/locked.json`, `reference_illustrated.png` | The locked identity |
| `content/starter_scripts.json` | 12 original scripts, used when the local writing model is unavailable |
| `workflows/n8n`, `workflows/comfy` | n8n exports and ComfyUI workflows |
| `factory/schema.sql` | Database schema |
| `data/factory.db`, `data/reels`, `data/logs` | Database, finished videos, logs (created on first run) |
| `samples` | The three test Reels rendered during the build |

## Fixing problems

| Problem | What to do |
|---|---|
| Token expired | `./factoryctl instagram connect` |
| A Reel failed | Open it on the dashboard, read the reason, press **Try again** |
| "Out of new scripts" | `ollama pull qwen3:8b`, then `./scripts/restart.sh` |
| Out of memory in photoreal mode | It already retries at 3/4 size. Set `comfyui.motion_clips: 0` |
| Disk nearly full | Rendering stops at 5 GB free. Delete old files in `data/reels` |
| n8n not wanted | Set `schedule.engine: builtin` and restart |

Back up `config/`, `identity/` and `data/factory.db`.

## Cost and licences

`factory/net.py` lets the service contact only this Mac, Meta and Hacker News; every other address is refused. n8n, Ollama and the installers make their own connections for updates and downloads. Your electricity, internet and Mac are not counted in the ₹0.

Kokoro voice, FLUX.2 klein 4B and its VAE, Wan 2.2 5B, Qwen3 and the SFace face check: Apache-2.0. YuNet: MIT. ComfyUI: GPL-3.0. Montserrat: OFL. n8n Community: Sustainable Use License, free for your own internal use but not for reselling as a service. Music is generated by `factory/music.py`.
