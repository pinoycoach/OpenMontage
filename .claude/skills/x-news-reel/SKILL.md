---
name: x-news-reel
description: Make a checked 9:16 reel from a short brief, in Nap's voice. X mode reacts to 1-2 real X posts (screenshots, word captions, kinetic text, end question; proven on KarenBench v3). Essay mode turns a short line of Nap's text into kinetic slam-text over an optional opener screenshot (proven on the 29 Nov essay reel). Use when Ben or Nap sends post links and a script, or a line to make into a reel.
---

# x-news-reel

Proven on `CODE_REEL_karenbench_v3_2026-11-29.mp4` (posted by Nap on X, 29 Nov 2026). Source handover:
`BEN_HANDOVER_x-reel-skill_2026-11-29.md` in KGL DELIVERIES.

## Input: Ben's brief -> `brief.json`
Ben sends 1-2 X post links, a script (hook, 4-6 lines, close question) and the date wording. Turn it into a
`brief.json` like `examples/karenbench_brief.json`:
- `posts`: url, `date_label` ("28 Nov 2026"), `highlight` (exact text in the post to highlight, as it appears, quotes included).
- `lines`: the script, one entry per spoken line, word for word.
- `banned`: words that must not be heard or captioned (always include "today", "yesterday", "tonight": relative
  dates only if still true when watched, e.g. "this week").
- `sections`, in order, each with the `lines` it covers:
  - `post` (1-2 of these, first): `post` index, `highlight_at` = the spoken word when the highlight and punch-in land.
  - `list`: `title` + `items` [[ON-SCREEN TEXT, spoken word that triggers it], ...] (bold kinetic list).
  - `statement`: optional `small` line, `mid` [text, trigger word], `big` [text, trigger word] (yellow).
  - `end`: `top` line + `big` close question (yellow); credits line for all posts is added automatically.

## Run
```bash
python .claude/skills/x-news-reel/scripts/x_news_reel.py brief.json <workdir>
```
1. Verifies each post's text, handle and time through the public fxtwitter API, then captures the real post from
   X's own embed at 3x (dark theme, transparent corners), with the highlight's position.
2. Reads the whole script once in the default voice: Inworld "nap bass" (`default-jfl5isenyc81jxu-mhrkeq__nap_bass`,
   `inworld-tts-1-max`, default settings, no processing), Nap's clone from his 60 s Resibo sample (default since
   29 Nov 2026). **Paid call: show the cost first** (about $10 per million characters: a 30 s reel is about $0.004).
   Brief `"voice": {"provider": "elevenlabs"}` uses the Resibo voice on ElevenLabs instead (about 0.4 credits a
   character). `--voice FILE --words FILE` reuses an existing read for $0.
3. Builds: frame 1 = first post (no fade-in); posts 900 px wide, centred, gentle push, punch-in capped at 960 px
   (always >= 60 px inside both edges) with a yellow highlighter on the key words; 0.25 s crossfades; word-by-word
   captions 2 frames early, 3 words a box, yellow on the spoken word; "Source: @handle on X, <date>" under each post;
   "AI-generated voice" label top-left; up to 4 Pixabay sound effects tied to visible events (highlight pop, whoosh on
   the second post, click on the first list item, low hit on the statement's big line); two-pass linear loudness to
   -14 LUFS, limiter, AAC 192k (160k overshoots true peak by about 3 dB); 0.8 s end fade.
4. Runs the three checks and writes `<name>-checks.txt` and `<name>-sheet-2fps.jpg`. Exit code 1 = a check failed.

## Music bed (optional, both modes)
```bash
python .claude/skills/x-news-reel/scripts/music.py bed.wav news      # or: essay, or your own prompt
```
Lyria 3.5 on the Gemini API: **$0.08 a song, show the cost first**; a blocked prompt ("recitation") is not charged, so
reword it (describe the feel, not a genre of existing music). Then add `--music bed.wav` to either mode: the bed starts
on frame 1, sits about 12 dB under the voice after a gentle sidechain duck, and fades out over 1.0 s with the video.
Lyria terms: commercial use of the song is not addressed and every song carries an inaudible SynthID watermark; tell
Nap before a reel with Lyria music is monetised.

## B-roll (hybrid, essay mode for now)
Add `"broll": [{"line": 1, "query": "candles in a dark church"}]` to an essay brief (or `"clip": "file.mp4"` for your
own footage). `scripts/broll.py` fetches a free Pixabay clip (key: environment variable `PIXABAY_KEY`), never
upscales (vertical >= 1080x1920 cover-cropped, else a landscape >= 1920 wide shown as a band), and writes the
credit to `credits.txt`. The clip plays full frame behind that line, dimmed to 40% (`"dim"`), with 0.25 s
crossfades; the opener screenshot hides while it plays and check 2 skips that stretch. Prefer queries without
people; check 4 lists any faces it sees. X mode B-roll: not built yet.

## Style memory
Nap's look lives in a style file in the **private** repo `pinoycoach/viral-reels-og-aistudio`, branch
`claude/relaxed-dijkstra-43hrm7`, at `kgl/reel-style.json` (never in this public repo). Pass it with `--style FILE`
or set `KGL_REEL_STYLE`. Without one, the defaults in `x_news_reel.py` reproduce the look approved on 29 Nov 2026.
- `settings`: `accent` (hex; keep yellow or white, Ben's checklist), `caption_size`, `words_per_caption`,
  `kinetic_size`, `blur_in` (0 = none), `text_y`, `broll_dim`, `screenshot_dim`, `music_under_db`, `sfx_volume`,
  `max_sfx`, `min_seconds` (10: Facebook pays from 10 s, per Nap) and `min_seconds_essay` (7: an essay hook reel
  is the hook for the long caption). Check 3 fails a shorter reel. Unknown keys stop the run.
- `rules`: every **lasting** note from Nap or Ben ("from now on", "always", "never", "make it the default", "I like
  this"): append `{date, from, note (their exact words), change}` and change the matching setting in the same
  commit. A one-off note ("for this reel") goes in the brief, not here. A note that no setting covers: add the rule,
  say plainly that the code does not do it yet, and propose the change.
- The report's first line names the style file and its rule count, so every reel shows which look it used.

## Essay mode
```bash
python .claude/skills/x-news-reel/scripts/essay_reel.py brief.json <workdir>
```
Brief like `examples/essay_brief.json`: `lines` (spoken, word for word), `display` (one per line, `|` breaks rows,
same words, case may change), `accent` (words shown yellow), `duration` (seconds, e.g. 12), optional `hit`
{line, word} for one low hit, optional `opener` {image (path next to the brief), credit, title rows, seconds}.
Frame 1 is the opener screenshot (960 px wide, never upscaled) with the title slamming in; then each phrase
reveals word by word as it is spoken (blur-in), the screenshot dims to 45% at the top with its credit line, and
the last line holds. Same voice, loudness, limiter and checks (check 2 measures the opener screenshot; n/a without
one; check 3 holds the exact duration). Personal or political briefs and their images stay out of this public repo:
keep them in the private repo or Drive.

## Hook and pacing (X mode; brief like `examples/karenbench_hook_brief.json`)
- `"hook": {"display": "HOW MUCH OF A|KAREN|IS YOUR AI?", "accent": ["KAREN"]}`: big text on frame 1 under the first
  post, for the length of line 0. Every hook word must come from line 0 (the run stops otherwise): compress or
  reorder the script's own words, never add a claim. For a different opening (the close question first, the
  punchline first), add that line as line 0 of the script.
- Post sections take `"highlights": [{"text": "Elon Musk", "at": "Elon", "line": 0}, ...]`: each is highlighted in the
  screenshot when its word is spoken and stays on; the card bumps (up to 954 px wide, inside the 60 px rule) on each
  one, and gaps over 2.2 s get an extra bump. The end card's big line lands on its last spoken word.
- The voice is tightened automatically: speech starts by 0.06 s and pauses between lines are cut to 0.30 s (cuts in
  the silent middle of each pause).

## The five checks (all must PASS before upload; paste the results with the upload)
1. **Words:** local speech-to-text (faster-whisper small.en) on the final file matches the script (letters identical
   or >= 97% similar; "Karen bench" for KarenBench is spacing only); no banned word in the audio or the captions.
2. **Screenshots in frame:** a frame every 0.5 s through the post sections; every card >= 60 px inside both edges,
   so the first and last letter of every line is visible.
3. **File:** 1080x1920, 30 fps, 25-32 s (flag to Ben if outside), -14 LUFS +-1, true peak < -1 dBTP, no frame darker
   than luma 8, frame 1 is the picture.

4. **Gemini watch + listen** (paid, about $0.01 a reel on `gemini-3.8-flash`; show the cost first): a 360x640 proxy
   goes inline to the Gemini API (`scripts/gemini_review.py`; key in the environment's network secrets for
   `generativelanguage.googleapis.com`, header `x-goog-api-key`). It must hear the script word for word and find no
   audio or visual problem a viewer would notice. Its "sensitive" list (faces, logos, political content) is for Nap
   and Ben, not a FAIL. `--no-gemini` skips it (say so in the report).

5. **Hook gate** (free): speech starts within 0.15 s; hook text is on frame 1; something changes on screen by 1.0 s;
   nothing sits still longer than 2.8 s (the AI label and the word captions do not count as a change). Essay mode:
   an opener with `seconds` over 0.15 fails it (the 29 Nov essay reel, voice at 1.8 s, would fail): use `"seconds": 0`.

If a check fails: fix the input or the script and re-run. Never hand-edit the output.

## Then
- Look at the 2 fps sheet yourself (faces beyond profile photos, anything cut off, captions over the card).
- Upload `CODE_REEL_<topic>_<YYYY-MM-DD>.mp4` (and a thumbnail frame of the highlight) to KGL DELIVERIES (folder
  `1xrrNwBztvx0bBsOgvitvHChG9c0rlPBL`) through the Google Drive connector; log DONE with files and cost.
- Gemini listens, but it is not a person: Ben QAs before Nap posts.

## Limits
No real person's voice or likeness beyond their public post screenshot with credit. No politics. No AI images of
Jesus, Mary or the saints. Never upscale. No posting: Nap posts. Spend: voice credits only (Inworld by default) unless Ben or
Nap okay more. Stop by 8 PM PHT.

## Needs in the session
Node + Playwright (pre-installed in cloud sessions), ffmpeg with libass, Python with numpy, Pillow,
`faster-whisper` (`pip install faster-whisper`), the Inter fonts, and the Inworld key (and, for the ElevenLabs
option, the ElevenLabs key) saved in the environment's network secrets.
