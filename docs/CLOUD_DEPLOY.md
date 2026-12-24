# Running without your Mac (GitHub Actions)

The illustrated renderer needs no GPU, so the whole cycle can run on GitHub's free runners. Your Mac can be off.

## What is different from the local setup

| | Local (Mac) | GitHub Actions |
|---|---|---|
| Scheduler | n8n | GitHub's cron, four runs a day |
| Dashboard | http://127.0.0.1:8787 | `state/STATUS.md` in the repo, and each run's summary |
| Token | macOS Keychain | Repository secret `FACTORY_IG_TOKEN` |
| New scripts | Local AI model (Ollama) | Not available. Only the 12 bundled scripts, about 6 days at 2 a day |
| Look | Illustrated or photoreal | Illustrated only |

GitHub often starts scheduled runs 5 to 30 minutes late. A slot is still posted up to 3 hours after its time.

## Setup

1. Create a **private** repository and put the contents of this folder in it, including the hidden `.github` folder.
2. Settings, Secrets and variables, Actions:
   - Secret `FACTORY_IG_TOKEN`: the Meta token.
   - Live posting and posting the three test videos first are both ON by default in this repository. Nothing is posted until the secret exists.
   - For a dry run, create the variable `FACTORY_LIVE` = `false` before adding the secret.
3. Actions tab: enable workflows, open **Reels factory**, press **Run workflow**.

The first run renders the three test videos (about 8 minutes). Each later run takes 2 to 5 minutes. A private repo gets 2,000 free minutes a month; this uses roughly 400.

## Stopping

To stop posting, disable the workflow in the Actions tab. Changing `FACTORY_LIVE` back does not stop it once it is live. A Reel already sent to Instagram cannot be recalled.

## State

The run commits `state/factory.db` after every cycle. That file is what prevents double posting, so do not delete or hand-edit it.

## What a run does now (Hindi stories)

- **Five slots a day** (08:30, 11:30, 14:30, 17:30, 20:30 IST) plus a late run that settles anything unconfirmed.
- **Stories**: 28 bundled ones in `content/stories_hi.json`, posted in order, three always kept ready ahead of their slot.
  `state/STATUS.md` shows how many are left. There is **no automatic writer**: two free services were tried on 23 Dec 2026.
  GitHub Models answered every request with a bare `OK` and wrote nothing; the anonymous Pollinations text model wrote
  repetitive stories without a twist that still passed every automatic check. The code path for a writer exists
  (`writer:` in `config/config.yaml`, checks in `content.auto_problems`) and stays off until a model's stories have been read.
- **Look**: fog, dust, rain when the story says it rains, lightning and a jolt on the twist, a large opening line on the first
  frame, subtitles in the speaker's colour with a name tag, and a closing "follow" card.
- **Caption**: Hindi in Latin letters (`caption_roman`). On-screen text stays in Devanagari.
- **Story teaser**: after each Reel is published, its first 10 to 20 seconds plus a card that points to the Reel go to Stories.
  A Story posted through the API cannot carry a link or a sticker. If Instagram refuses Stories for this account, the Reel is
  unaffected and the refusal is written to `state/STATUS.md`. Turn it off with `instagram.story_teaser: false`.
- **Upload**: Instagram processes the video inside the upload request and answers `ProcessingFailedError` when that takes longer
  than about half a minute, although the container usually finishes moments later. The publisher therefore watches the same
  container, sends the bytes into it once more if it is still waiting, and replaces it only if it really ended in an error. A
  container that is still processing when the run ends is picked up by the next run without rendering again.
- **Minutes**: a story run takes about 8 to 10 minutes, so five a day use roughly 1,300 to 1,600 of a private repository's
  2,000 free minutes a month. Other private repositories on the same account draw on the same allowance.

## The public copy and its own clock

GitHub's scheduler turned out to start scheduled workflows only two or three times a day on this account, hours away from
the cron time, and a private repository on the free plan has too few minutes for thirteen Reels a day. This public copy
solves both inside GitHub:

- **Minutes**: standard runners are free for public repositories.
- **Clock**: every run starts the next one and tells it which `wait-<minutes>` environment to wait in
  (Settings > Environments: `wait-15`, `wait-45`, `wait-75`, `wait-330`, each with a wait timer of that many minutes).
  Wait timers exist only for public repositories on the free plan, and waiting is not billed. Exactly one run is waiting at
  any time; any other run (a cron start, "Run workflow", a push to `.github/run-now`) restarts the chain if it broke, and
  so does the small "Clock check" workflow whenever GitHub starts it.
- **When a post cannot go out** (switched off, no token, no stories left, Instagram refuses), the next try comes after
  15 minutes, then 45, then every 75, so a standing problem costs a run every hour and a quarter and no more.
- **Catching up**: a slot stays open for five hours. If the clock stood still for a while, the missed slots are posted
  one hour apart until the day is back on time, so the day still ends with thirteen. Slots of the day before are not
  caught up after 01:00 at night (`schedule.night_cutoff`).
- **Schedule**: one Reel every hour, day and night (`schedule.slots`, 24 a day, since 24 December 2026). A run wakes a
  few minutes before the hour and the Reel is public about eight minutes past. When the slots are changed, set
  `schedule.starts` to the time of the change, or the hours before it are caught up as if they had been missed.
- **Instagram's daily allowance**: the account's own figure is read before every post (Meta's pages give both 50 and 100
  in 24 hours). Reels come first; a Story teaser is skipped when fewer than six posts of the allowance are left.
- **No line on the picture**: `content.screen_label: false` leaves the small "AI story, fiction" line off the video. The
  post still carries Instagram's AI label (asked for on Stories too) and the caption still says the story is fiction.
- **Story writer (off until tested)**: `writer:` in `config/config.yaml` can ask Google's Gemini API for new stories, three
  per request, with the key in the secret `FACTORY_GEMINI_KEY`. It is free only while the key's Google project shows
  "Free tier" in AI Studio; that tier gives `gemini-4-hydrogen` 5 requests a minute and 20 a day, and the writer keeps to
  12 a day by itself. A push that changes `.github/run-now` with the words writer-probe in square brackets in its message
  runs only the writer test: it posts nothing, queues nothing and writes what it found, with three full sample stories,
  to `state/writer_probe.md`. Read those stories before setting `writer.enabled: true`.
- **One post right now**: a commit that changes `.github/run-now` and has `[post-now]` in its message, or "Run workflow"
  with "post_now" ticked, posts the next story at once. The daily limit and the minimum gap still apply.
- **Since 24 December 2026 this copy is the live one.** The private copy has no trigger left except its manual button;
  do not press that button while `.github/live` exists here.
- **Switch**: this copy posts nothing until the file `.github/live` exists in the repository and the `FACTORY_IG_TOKEN`
  secret is set. Only one copy of the factory may be live at a time: switch the other one off first, copy its
  `state/factory.db` here, then add `.github/live` in the same commit. Deleting that file switches this copy off again.
- **Newest state, always**: a run works on the newest commit of `main`, not on the commit it was started from, because a
  run that waited in a timer was started hours earlier.
- **Accounts that must never be used** are listed in `config/config.yaml` by the SHA-256 of their username, so the names
  themselves are not in this repository.
