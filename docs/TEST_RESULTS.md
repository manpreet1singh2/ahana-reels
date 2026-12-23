# Test results, 23 December 2026

Tested on a 2-core Linux machine without a GPU, not on your Mac. `./factoryctl test-videos` repeats the video checks there. To repeat the code tests: `.venv/bin/python -m pytest tests`.

## Tested and working

| Area | Evidence |
|---|---|
| Automated tests | 51 of 51 pass |
| Test videos | 3 of 3 pass 18 technical checks: 1080x1920, H.264/AAC, 19 to 21 s, about -15 LUFS, no edit list, no black or frozen frames, subtitles match the script and sit on speech |
| Illustrated face | Same measurements in every frame. Changing one number blocks rendering |
| Voice | Real Kokoro model. Pitch 200 to 202 Hz across all three videos; a different voice is detected |
| Photoreal face check | Same person after rotation, scaling and lighting changes: 0.91 to 0.96. 139 other faces: 0.29 at most. Pass mark: 0.45 |
| Publishing logic | Against a simulated Meta server: lost answers, crash mid-publish, dropped upload, refused post, expired token, quota, 8 runs at once, 2 days of schedule. Never posted twice |
| n8n 2.50.18 | Workflows imported and ran on schedule; the production workflow made a finished Reel unattended (test copies set to every minute) |
| ComfyUI 0.50.0 | Accepted all three workflows. Image upload and download work |
| Dashboard | Works at desktop and phone width; rejects requests without its key |
| Start, stop | Rehearsed from a clean copy on Linux |

## Not tested

| Area | Why |
|---|---|
| Real Instagram posting | Needs your account and token |
| The Mac installer, Keychain, autostart | No Mac was linked |
| Photoreal pictures and motion clips | Needs a GPU and model downloads. Whether the AI holds the face well enough to pass, and how long it takes, is unknown until you run it |
| Scripts from Qwen3 through Ollama | Model could not be downloaded here. The write, reject and rewrite loop was tested with a stand-in |
| Live Hacker News research | Site was blocked here. Failure is handled |
| How the voice sounds | Measured, not heard. Please listen to the samples |

## Limits

- Originality is checked against your own past scripts, not the whole internet.
- "Fact-checked" means scripts containing statistics, study claims, health or money advice are rejected. It does not prove every sentence true.
- The checks are word rules. They will miss some bad scripts, so skim the queue on the dashboard.
- Subtitle sentence timing is exact; the split inside a sentence is estimated.
- An automatic check cannot confirm that a photoreal face looks adult. You decide that when you lock it.
