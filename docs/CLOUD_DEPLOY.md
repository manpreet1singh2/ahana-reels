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

- **Two Reels a day, morning and evening** (see "The public copy and its own clock" below for the schedule and how it keeps time).
- **Stories**: the bundled ones in `content/stories_hi.json` (68 on 26 Dec 2026), posted in order, three always kept ready
  ahead of their slot; `state/STATUS.md` shows how many are left. A cloud writer adds new ones: see "The story writer" at
  the end. Two other free services were tried on 23 Dec 2026 and dropped: GitHub Models answered every request with a
  bare `OK`, and the anonymous Pollinations text model wrote repetitive stories without a twist.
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
- **Schedule**: two Reels a day since 30 December 2026 (`schedule.slots`: 08:00 and 19:00 IST; `max_per_day: 2`,
  `min_gap_minutes: 120`, `slot_grace_minutes: 240`). A missed morning slot is still posted until 12:00 and never on top of the
  evening one. The gaps are 11 and 13 hours, so a chain needs about four short runs per gap with the timers `wait-330/75/45/15`
  (`schedule.timers`). Optional: create a `wait-600` environment (wait timer 600 minutes) and add 600 to `schedule.timers`; the
  chain then needs about two runs per gap. When the slots are changed, set `schedule.starts` to the time of the change, or the
  slots before it are caught up as if they had been missed.
- **Instagram's daily allowance**: the account's own figure is read before every post (Meta's pages give both 50 and 100
  in 24 hours). Reels come first; a Story teaser is skipped when fewer than six posts of the allowance are left.
- **No line on the picture**: `content.screen_label: false` leaves the small "AI story, fiction" line off the video. The
  post still carries Instagram's AI label (asked for on Stories too) and the caption still says the story is fiction.
- **Story writer**: `writer:` in `config/config.yaml`; see "The story writer" below.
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

## The story writer

New stories come from a cloud model so that the bundled ones never run out. What is written here was measured on
24 December 2026 from GitHub Actions; `./factoryctl writer-probe` repeats the measurement at any time (a push that changes
`.github/run-now` with the word writer-probe in square brackets in its message runs only that test: it posts nothing,
queues nothing and writes what it found, with full sample stories, to `state/writer_probe.md`).

**Groq (in use).** Two keys, pasted by the owner into the secrets `FACTORY_GROQ_KEY` (the main key) and
`FACTORY_GROQ_KEY_2` (a spare key from a second account).

- *Free or not.* Every answer from Groq carries its key's limits in the headers. Both keys showed the Free plan's:
  100 requests a day and 8,000 tokens a minute for each model. The writer reads them on every answer; a key whose limits
  are larger is on a paid plan, where requests are charged, and it is set aside at once with an error in the status page.
- *When the spare key is used.* When the main key itself fails: Groq refuses it, its plan is not the Free plan, or Groq or
  the network give errors on every model. It is **not** used because the main key reached a rate limit. Groq's
  acceptable-use policy forbids use beyond the published limits "by registering multiple accounts or orchestrating usage
  between multiple organizations" (console.groq.com/docs/legal/ai-policy). A model at its limit is left alone until the
  limit resets, and the factory takes a bundled story meanwhile. For the same reason both keys together keep to 40
  requests and 180,000 tokens a day, under what one Free account allows; the factory needs about 24 stories a day.
- *The minute's tokens.* Groq sets the instructions plus the whole of `max_completion_tokens` against the 8,000 tokens
  a minute before it answers, and thinking counts like the answer. So one story is asked for in a request, with the
  shorter instructions (`lean_prompt`), no thinking for the writer, and a pause between requests.
- *The writer: `qwen/qwen3.8-27b`.* Left to invent a story, the free models wrote muddled ones that still passed the
  automatic checks. So the writer is given a ready-made plot (the hook, a clue and the ending) from
  `content/plots_en.json` and tells it in Hindi; a plot is used once, and one that twice gives no usable story is passed
  over. When the plots are used up the writer invents from a premise again: add plots before that happens. Qwen tells a
  plot fairly well but misspells a word here and there, and on the Free plan it has only 1,000 output tokens a minute,
  about one short story: Groq refuses some of its requests ("Request too large ... OTPM"). `openai/gpt-oss-120b` is not
  used as a writer: even from a plot, and with more thinking, its stories had wrong speakers and lines that made no sense.
- *The editor: `openai/gpt-oss-120b`.* Every story that passes the automatic checks is read by a second model with a
  strict brief (`content.JUDGE_SYSTEM`): a garbled or misspelled word, a line in the wrong mouth, a name that changes or an
  ending that does not follow the plot, and the story is held back. In the test of 24 Dec 2026 it held back all three
  stories it read, each for faults that were really there. With `writer.judge: true` nothing goes out unread; when the
  editor cannot be reached, nothing written goes out at all.
- *What to expect.* Few written stories get through: this is a top-up and a safety net, not the main source. The reels
  keep their quality because the bundled stories come first; `state/STATUS.md` has a line for the writer (stories
  written, drafts held back, the next plot). **Keep adding bundled stories** to `content/stories_hi.json`; they are what
  keeps a Reel going out every hour.
- *Which stories go out.* The bundled stories first. The writer takes over when `bank_reserve` (12) of them are left;
  those are kept for the hours in which the writer gives nothing, so that a Reel still goes out. A slot that finds the
  queue empty takes a bundled story at once and does not wait for the writer.

**Gemini (tested, not used).** With the owner's key in `FACTORY_GEMINI_KEY`: `gemini-4-hydrogen`, `gemini-helium` and
`gemini-3.8-flash` answered "high demand" (503) to nearly every request over two hours, which is what the free tier's
lower priority looks like. The Flash-Lite models answered every time, but they are charged for once a project has billing,
and the key's free tier could not be kept in sight: one refusal named it ("limit: 15 requests per minute on Free Tier"),
and later 31 requests within a minute were all accepted. Gemma 4, which has no paid tier at all, answered small questions
and refused or timed out on story-sized ones. The code stays (`provider: gemini`): models that can be billed are asked
only with `billable_ok: true` and after a daily check that the key is still held to the free tier's limits.



## The photo look (ComfyUI)

Stories can be shown as photoreal stills instead of the drawn look: one photo per shot, a slow
camera on it, the same voices, subtitles and music as before. The photos are made by
[ComfyUI](https://github.com/Comfy-Org/ComfyUI) with open models, on GitHub's free machine.
No key, no account, no payment: ComfyUI is started with `--offline`, which also leaves out its
paid partner nodes, and it is only ever reached on the machine it runs on.

What it is and is not:

- The machine has no graphics card, so ComfyUI runs on the processor. That rules out the large
  models and all video models. What fits is Stable Diffusion 1.5 (the Realistic Vision 6.0 B1
  model) with the LCM LoRA, which needs 6 steps instead of 30: about two minutes a photo at
  512x896 with guidance 1.8 (at guidance 1 it is twice as fast but ignores who the person is).
- The people in the photos do not move or speak. It is photos with camera movement, not filmed
  video. Moving people need a graphics card, which nothing free offers at one Reel an hour.
- A face stays "the same kind of person" from shot to shot (same age, hair, clothes, written
  word for word in every prompt; every portrait of one person starts from the same seed), not
  guaranteed identical. Dialogue shots reuse the same photo of a speaker, as a film cuts back to
  the same camera position, which keeps that face exact.
- Every person is written as an adult with an age; no child is ever asked for. Women's clothes
  are asked for fully covered, and revealing clothes are in the negative prompt.
- **Exposure check.** Every picture goes through a nudity detector (NudeNet) before it is kept; a picture that shows too much,
  or a face where the shot should show nobody, is made again with another seed, and when no try is fit the set is not stored
  (a note `blocked-<story>-<set>.txt` says so). It does not catch tight or revealing clothes that show no skin it knows, so a
  set is still looked at by a person before use.
- **Women.** `photo.women: false`: a story with a woman in any picture keeps the drawn look. The Realistic Vision model drew
  women in tight or revealing clothes with every setting tried (24 Dec 2026). `photo.with_women` names the model for such
  stories (plain Stable Diffusion 1.5, which kept all five test women dressed as described), ready for when the switch is
  turned on and a set has been looked at.
- **Test pictures** of the model trials are stored encrypted (`config/review_public.pem`); `photos-clear` empties the store.

How it runs:

1. `content/shots_en.json` says, per story, how each person looks and what each scene shows.
   It is written by hand, like the stories. A story without an entry keeps the drawn look.
2. The **Photos** workflow (`.github/workflows/photos.yml`, steps in `scripts/photos_ci.sh`)
   looks `photo.ahead` stories down the queue and makes the sets that are missing: a first job
   deals the stories out, up to 14 jobs make them side by side (one story each when there are
   few), and each finished set is stored as one zip file on the release `photo-stills`. It is
   started by changing the file `.github/photos-now` or with "Run workflow", and starts itself
   again while sets are missing and the last run made some.
3. **A set is looked at before it is used.** `review.py` (a helper outside the repository) lays a
   set out on a contact sheet; a set that is fine is passed by writing its key as `"ok"` into
   the story's entry in `content/shots_en.json`. Change one prompt or seed and it is another
   set, to be looked at again. A single bad picture is made again by giving it another seed
   (`"seeds": {"<shot>": 1}` in the entry); the Photos run then makes only that picture.
4. The posting run fetches the sets of the next three stories. With `photo.live: true` a story
   whose set is complete and passed is made from the photos; in every other case the Reel is
   made in the drawn look. A post never waits for a photo.

Switches in `config/config.yaml`, section `photo`: `enabled` (make sets), `live` (use passed
sets in posts), `review` (false would use sets nobody looked at: leave it true), `version`
(raise it to have every set made again). To go back to the drawn look, set `live: false`.

What went wrong at first (24 Dec 2026): the first three Photos runs made nothing and said
"0 sets to make". The factory could not start on that machine (the drawing library needs
`libEGL`, which the posting workflow installs and the Photos workflow did not), and the workflow
took the silence for zero. The setup step now installs the library and fails if the factory
does not start.

Not used, and why: the NVIDIA API key (build.nvidia.com). Its free access is a trial for
testing and evaluation; NVIDIA's trial terms do not allow production use or giving the generated
content to others, so nothing made with it may be posted.



## The voice (stories)

Stories are spoken by **Kokoro** (`hf_alpha`, slightly slow, with a little room and warmth added). **VoxCPM2** (OpenBMB,
Apache-2.0, Hindi) is built in but switched off (`voice.voxcpm.enabled: false`): on the free processor it needs about seven
seconds of work for each second of speech, so a story did not finish in time (tests of 25-26 Dec 2026, workflow "Voice test").
Switching it on only makes sense on a faster machine.

- One voice per person within a story; pauses are longer after questions and dots, but a story must stay under 64 seconds.
- Not used: the repository allmybusinessorg/Freeelevenlabs. It is a Windows desktop program around the same model, not
  ElevenLabs, and was not reviewed.

## Insights and Facebook

- **Insights**: every six hours the run reads views, reach, shares, saves and watch time of the last Reels and shows them in
  `state/STATUS.md`. If the token lacks the permission, one warning is written and posting goes on.
- **Facebook Page copy**: `facebook.enabled: true` puts each Reel also on the Page linked to the Instagram account. It needs a
  token with `pages_manage_posts`; until then each Reel logs a warning and nothing else changes. Monetization on Facebook is by
  Meta's invitation only; nothing in this project can apply for it.
