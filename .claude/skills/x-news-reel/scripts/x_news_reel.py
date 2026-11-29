#!/usr/bin/env python3
"""x-news-reel: brief.json -> checked 1080x1920 reel reacting to 1-2 real X posts.

Usage:
  python x_news_reel.py BRIEF.json WORKDIR [--voice FILE --words FILE] [--music BED.wav] [--style FILE] [--no-gemini]

--voice/--words reuse an existing read (words = [[word, start, end, line_index], ...]) and skip the
paid TTS call. Without them the script reads the script once with Inworld "nap bass" (default) or ElevenLabs Resibo
(brief "voice": {"provider": "elevenlabs"}); keys are injected by the session proxy.
Writes WORKDIR/CODE_REEL_<topic>_<date>.mp4, a 2 fps sheet and a checks report; exits 1 if a check fails.
"""
import json, os, re, subprocess, sys, base64, urllib.request, difflib
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
# Style memory: the look as named settings. Defaults = the look Nap approved on 29 Nov 2026 (KarenBench v3, essay reel).
# A style file (--style FILE or env KGL_REEL_STYLE; Nap's lives in the private repo) overrides any of them:
# {"settings": {...}, "rules": [{"date", "from", "note", "change"}]}.
STYLE = {"accent": "#FFD700", "caption_size": 92, "words_per_caption": 3, "kinetic_size": 112, "blur_in": 8,
         "text_y": 1270, "broll_dim": 0.4, "screenshot_dim": 0.45, "music_under_db": 12, "sfx_volume": 1.0, "max_sfx": 4,
         "min_seconds": 10, "min_seconds_essay": 7}   # Nap, 29 Nov: Facebook pays from 10 s; an essay hook reel may be 7 s
STYLE_INFO = {"path": None, "rules": 0}


def load_style(args):
    path = args[args.index("--style") + 1] if "--style" in args else os.environ.get("KGL_REEL_STYLE")
    if path:
        d = json.load(open(path)); unknown = set(d.get("settings", {})) - set(STYLE)
        if unknown: raise SystemExit(f"style file has unknown settings {sorted(unknown)}; known: {sorted(STYLE)}")
        STYLE.update(d.get("settings", {})); STYLE_INFO.update(path=path, rules=len(d.get("rules", [])))


def ass_col(hexrgb):
    h = hexrgb.lstrip("#"); return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&".upper()
SFX = os.path.join(HERE, "../../../../.agents/skills/hyperframes-media/assets/sfx/")  # Pixabay licence, see CREDITS.md
FPS, LEAD = 30, 2 / 30
W_, H_ = 1080, 1920
BG = (15, 20, 25)
BASE, ZMAX = 900, 960 / 900          # 900 px wide, never wider than 960 (>= 60 px inside both edges)
# Default (Nap, 29 Nov 2026): Inworld "nap bass", cloned from his 60 s Resibo sample. Brief "voice": {"provider": "elevenlabs"} switches back.
VOICES = {"inworld": {"voice_id": "default-jfl5isenyc81jxu-mhrkeq__nap_bass", "model": "inworld-tts-1-max"},
          "elevenlabs": {"voice_id": "a2LRbFGZQYkV5Qc6kKql", "model": "eleven_multilingual_v2",
                         "settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0,
                                      "use_speaker_boost": True, "speed": 1.0}}}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffdur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def tweet_id(url):
    return re.search(r"status/(\d+)", url).group(1)


# ---------- 1. posts: verify text, capture screenshots ----------
def norm_sections(brief):
    """Each post section gets a list of highlights [{text, at, line?}] (the old single highlight still works)."""
    for s in brief["sections"]:
        if s["type"] != "post": continue
        hl = list(s.get("highlights", []))
        if not hl and s.get("highlight_at") and brief["posts"][s["post"]].get("highlight"):
            hl = [{"text": brief["posts"][s["post"]]["highlight"], "at": s["highlight_at"]}]
        s["highlights"] = hl


def posts_step(brief, wd):
    out = []
    for k, p in enumerate(brief["posts"]):
        needles = [h["text"] for s in brief["sections"] if s["type"] == "post" and s["post"] == k for h in s["highlights"]]
        tid = tweet_id(p["url"])
        d = json.load(urllib.request.urlopen(f"https://api.fxtwitter.com/i/status/{tid}", timeout=30))["tweet"]
        png, boxf = f"{wd}/post{k}.png", f"{wd}/post{k}_box.json"
        run(["node", os.path.join(HERE, "shot.js"), tid, json.dumps(needles), png, boxf])
        im = Image.open(png).convert("RGBA")
        bg = Image.new("RGBA", im.size, BG + (255,)); bg.alpha_composite(im); bg.convert("RGB").save(png)
        out.append({"png": png, "boxes": dict(zip(needles, json.load(open(boxf)))), "handle": d["author"]["screen_name"],
                    "created_at": d["created_at"], "text": d["text"]})
        print(f"post {k}: @{d['author']['screen_name']} {d['created_at']}: {d['text']!r}")
    return out


# ---------- 2. voice ----------
def voice_step(brief, wd):
    prov = brief.get("voice", {}).get("provider", "inworld")
    v = {**VOICES[prov], **brief.get("voice", {})}
    lines = brief["lines"]; text = " ".join(lines)
    if prov == "inworld":
        body = {"text": text, "voiceId": v["voice_id"], "modelId": v["model"],
                "audioConfig": {"audioEncoding": "MP3", "sampleRateHertz": 48000}, "timestampType": "WORD"}
        r = urllib.request.Request("https://api.inworld.ai/tts/v1/voice", data=json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json"})
        d = json.load(urllib.request.urlopen(r, timeout=180))
        print(f"Inworld characters: {d['usage']['processedCharactersCount']} (about ${d['usage']['processedCharactersCount'] * 10e-6:.4f})")
        open(f"{wd}/voice.mp3", "wb").write(base64.b64decode(d["audioContent"]))
        a = d["timestampInfo"]["wordAlignment"]
        toks = [(x, s, e) for x, s, e in zip(a["words"], a["wordStartTimeSeconds"], a["wordEndTimeSeconds"]) if re.search(r"[A-Za-z0-9]", x)]
        words = [[x, None, None, li] for li, l in enumerate(lines) for x in l.split()]
        if len(words) != len(toks):
            raise SystemExit(f"Inworld returned {len(toks)} words for {len(words)} script words; check the script for symbols it splits")
        for wd_, (x, s, e) in zip(words, toks): wd_[1], wd_[2] = s, e
        json.dump(words, open(f"{wd}/words.json", "w"))
        return f"{wd}/voice.mp3", words
    body = {"text": text, "model_id": v["model"], "voice_settings": v["settings"]}
    r = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{v['voice_id']}/with-timestamps?output_format=mp3_44100_128",
                               data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(r, timeout=180); d = json.load(resp)
    print("ElevenLabs credits:", resp.headers.get("character-cost"))
    open(f"{wd}/voice.mp3", "wb").write(base64.b64decode(d["audio_base64"]))
    cs, ce = d["alignment"]["character_start_times_seconds"], d["alignment"]["character_end_times_seconds"]
    words, pos = [], 0
    for li, l in enumerate(lines):
        for x in l.split():
            i = text.index(x, pos); j = i + len(x) - 1; pos = j + 1
            words.append([x, cs[i], ce[j], li])
    json.dump(words, open(f"{wd}/words.json", "w"))
    return f"{wd}/voice.mp3", words


def prep_voice(voice, words, wd):
    """Hook rule: speech starts within 0.15 s, and pauses between lines are cut to 0.30 s. Cuts sit in the silent
    middle of each pause (5 ms fades), so no word is touched. Returns the new voice file and shifted word times."""
    SR = 48000
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", voice, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                                     capture_output=True).stdout, np.float32).copy()
    cuts = []   # (start, end) seconds to remove
    if words[0][1] > 0.08: cuts.append((0.0, words[0][1] - 0.05))
    for a, b in zip(words, words[1:]):
        gap = b[1] - a[2]
        if b[3] != a[3] and gap > 0.36:
            mid = (a[2] + b[1]) / 2; rm = gap - 0.30
            cuts.append((mid - rm / 2, mid + rm / 2))
    if not cuts: return voice, words
    parts, pos, f = [], 0, int(0.005 * SR); ramp = np.linspace(0, 1, f, dtype=np.float32)
    for c0, c1 in cuts:
        seg = x[pos:int(c0 * SR)].copy()
        if len(seg) > 2 * f: seg[-f:] *= ramp[::-1]
        parts.append(seg); pos = int(c1 * SR)
    tail = x[pos:].copy(); parts.append(tail)
    for seg in parts[1:]:
        if len(seg) > 2 * f: seg[:f] *= ramp
    out = f"{wd}/voice_tight.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s16le", out],
                   input=np.concatenate(parts).tobytes(), check=True)
    def shift(t): return t - sum(min(t, c1) - c0 for c0, c1 in cuts if t > c0)
    nw = [[w[0], shift(w[1]), shift(w[2]), w[3]] for w in words]
    print(f"voice tightened: {sum(c1 - c0 for c0, c1 in cuts):.2f} s of silence removed in {len(cuts)} cuts; first word at {nw[0][1]:.2f} s")
    return out, nw


def plan_events(secs, words):
    """Pacing rule: something changes on screen by 1.0 s and at least every 2.8 s. In post sections each highlight is an
    event (highlighter + a quick card bump); gaps over 2.2 s get an extra bump. Bumps stay inside the 60 px margin."""
    n = 0
    for s in secs:
        if s["type"] != "post": continue
        hs = sorted((word_t(words, h["at"], [h["line"]] if "line" in h else s["lines"]) - LEAD, h["text"]) for h in s["highlights"])
        s["hl_times"] = hs
        prev, bumps, first = s["t0"], [], (n == 0)
        for nxt in [t for t, _ in hs] + [s["t1"]]:
            lim = 0.9 if first else 2.2
            while nxt - prev > lim:
                prev += 0.7 if first else 2.0; bumps.append(prev); first = False; lim = 2.2
            if nxt < s["t1"]: bumps.append(nxt)
            prev = nxt; first = False
        s["bumps"] = sorted(bumps); n += 1


# ---------- 3. timeline ----------
def word_t(words, key, lines_):
    for x in words:
        if x[3] in lines_ and (x[0] == key or x[0].strip("'\".,:;?!“”‘’") == key.strip("'\".,:;?!“”‘’")):
            return x[1]
    raise SystemExit(f"word {key!r} not found in lines {lines_}")


def timeline(brief, words, aud):
    secs = brief["sections"]
    for s in secs:
        s["t0"] = min(x[1] for x in words if x[3] == s["lines"][0])
    secs[0]["t0"] = 0.0
    D = round(aud + 0.9, 2)
    for i, s in enumerate(secs):
        s["t1"] = secs[i + 1]["t0"] if i + 1 < len(secs) else D
    return secs, D


# ---------- 4. captions + cards (ASS) ----------
HDR = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display ExtraBold,92,&H00FFFFFF,&H00FFFFFF,&H14000000,&H14000000,1,0,0,0,100,100,0,0,3,20,0,2,60,60,470,1
Style: Lbl,Inter,34,&H00FFFFFF,&H00FFFFFF,&H66000000,&H66000000,0,0,0,0,100,100,0,0,3,9,0,7,42,42,54,1
Style: Src,Inter,34,&H00B0B0B0,&H00B0B0B0,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,60,60,150,1
Style: Head,Inter Display ExtraBold,64,&H00A0A0A0,&H00A0A0A0,&H00000000,&H00000000,1,0,0,0,100,100,6,0,1,0,0,5,60,60,0,1
Style: Big,Inter Display ExtraBold,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1
Style: Mid,Inter Display ExtraBold,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1
Style: Small,Inter,52,&H00B0B0B0,&H00B0B0B0,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1
Style: Hook,Inter Display Black,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,50,50,0,1
Style: Huge,Inter Display ExtraBold,150,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,40,40,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
WHT = "{\\c&HFFFFFF&}"
HOOK_Y = 1110
POP = "{\\fscx135\\fscy135\\t(0,140,\\fscx100\\fscy100)}"


def ts(t):
    t = max(0, t); return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_step(brief, words, secs, posts, D, path):
    ev = []; acc = ass_col(STYLE["accent"]); YEL = "{\\c" + acc + "}"; n = int(STYLE["words_per_caption"])
    groups = []
    for i in range(len(brief["lines"])):
        lw = [x for x in words if x[3] == i]; groups += [lw[k:k + n] for k in range(0, len(lw), n)]
    flat = [(g, j) for g in groups for j in range(len(g))]
    for n, (g, j) in enumerate(flat):
        st = 0 if n == 0 else g[j][1] - LEAD
        en = (flat[n + 1][0][flat[n + 1][1]][1] - LEAD) if n + 1 < len(flat) else D
        pop = "{\\fscx112\\fscy112\\t(0,90,\\fscx100\\fscy100)}" if j == 0 else ""
        ev.append(f"Dialogue: 5,{ts(st)},{ts(en)},Cap,,0,0,0,,{pop}" + " ".join((YEL + x[0] + WHT) if k == j else x[0] for k, x in enumerate(g)))
    ev.append(f"Dialogue: 6,{ts(0)},{ts(D)},Lbl,,0,0,0,,AI-generated voice")
    if brief.get("hook"):   # big hook text on frame 1, under the first post, for the length of line 0
        hk = brief["hook"]; nrm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
        src = {nrm(w) for w in brief["lines"][0].split()}
        extra = [w for w in hk["display"].replace("|", " ").split() if nrm(w) not in src]
        if extra: raise SystemExit(f"hook words {extra} are not in the first line; the hook must use the script's own words")
        t_end = min(x[1] for x in words if x[3] == 1) - LEAD if len(brief["lines"]) > 1 else D
        rows = ["{\\c" + acc + "}" + r + WHT if any(a in r.split() for a in hk.get("accent", [])) and len(r.split()) == 1 else
                " ".join(("{\\c" + acc + "}" + w + WHT) if w in hk.get("accent", []) else w for w in r.split()) for r in hk["display"].split("|")]
        ev.append(f"Dialogue: 4,{ts(0)},{ts(t_end)},Hook,,0,0,0,,{{\\fad(0,150)\\pos(540,{HOOK_Y})\\fscx112\\fscy112\\t(0,150,\\fscx100\\fscy100)}}" + "\\N".join(rows))
    used = []
    for s in secs:
        L = s["lines"]; a, b = s["t0"], s["t1"] - 0.05
        if s["type"] == "post":
            p = brief["posts"][s["post"]]; used.append(s["post"])
            ev.append(f"Dialogue: 6,{ts(a)},{ts(b)},Src,,0,0,0,,Source: @{posts[s['post']]['handle']} on X, {p['date_label']}")
        elif s["type"] == "list":
            ev.append(f"Dialogue: 4,{ts(a - 0.2)},{ts(b)},Head,,0,0,0,,{{\\fad(200,0)\\pos(540,470)}}{s['title']}")
            for k, (lab, key) in enumerate(s["items"]):
                ev.append(f"Dialogue: 4,{ts(word_t(words, key, L) - LEAD)},{ts(b)},Big,,0,0,0,,{{\\pos(540,{690 + k * 150})}}{POP}{lab}")
        elif s["type"] == "statement":
            if s.get("small"):
                ev.append(f"Dialogue: 4,{ts(a)},{ts(b)},Small,,0,0,0,,{{\\fad(150,0)\\pos(540,560)}}{s['small']}")
            if s.get("mid"):
                ev.append(f"Dialogue: 4,{ts(word_t(words, s['mid'][1], L) - LEAD)},{ts(b)},Mid,,0,0,0,,{{\\pos(540,760)}}{POP}{s['mid'][0]}")
            if s.get("big"):
                ev.append(f"Dialogue: 4,{ts(word_t(words, s['big'][1], L) - LEAD)},{ts(b)},Big,,0,0,0,,{{\\pos(540,1010)\\c{acc}}}{POP}{s['big'][0]}")
        elif s["type"] == "end":
            ev.append(f"Dialogue: 4,{ts(a)},{ts(D)},Mid,,0,0,0,,{{\\fad(150,0)\\pos(540,640)}}{s['top']}")
            t_big = max(a, [x for x in words if x[3] in L][-1][1] - LEAD)   # the big line lands on its last spoken word
            ev.append(f"Dialogue: 4,{ts(t_big)},{ts(D)},Huge,,0,0,0,,{{\\pos(540,820)\\c{acc}}}{POP}{s['big']}")
            handles = " and ".join("@" + posts[i]["handle"] for i in sorted(set(used)))
            ev.append(f"Dialogue: 6,{ts(a)},{ts(D)},Src,,0,0,0,,Posts: {handles} on X")
    hdr = HDR.replace("Style: Cap,Inter Display ExtraBold,92,", f"Style: Cap,Inter Display ExtraBold,{STYLE['caption_size']},")
    open(path, "w").write(hdr + "\n".join(ev) + "\n")


def lufs(f):
    eb = subprocess.run(["ffmpeg", "-i", f, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)[-1])


def music_chain(music, voice, D, idx, vlab):
    """Bed from Lyria (or any licensed track): starts on frame 1, about 12 dB under the voice after a gentle sidechain
    duck (measured on KarenBench: 7 dB pre-duck gives ~12 dB under), 1.0 s fade-out ending with the video. Returns (inputs, filtergraph, voice label, bed label)."""
    g = (lufs(voice) - (STYLE["music_under_db"] - 5)) - lufs(music)   # -5: the gentle duck takes about 5 dB more
    fc = (f"[{idx}:a]aresample=48000,atrim=0:{D},asetpts=N/SR/TB,volume={g:.2f}dB,afade=t=out:st={D - 1.0}:d=1.0[bedraw];"
          f"{vlab}asplit[vmix][vkey];[bedraw][vkey]sidechaincompress=threshold=0.08:ratio=2:attack=15:release=300[bed];")
    return ["-i", music], fc, "[vmix]", "[bed]"


# ---------- 5. audio: voice + up to 4 event sound effects, loudness, peak ----------
def audio_step(voice, words, secs, D, wd, limit_db=-2.0, music=None):
    cues = []
    post_secs = [s for s in secs if s["type"] == "post"]
    for n, s in enumerate(post_secs):
        if n > 0: cues.append(("whoosh-short.mp3", s["t0"] - 0.17, 0.30))
        late = [t for t, _ in s.get("hl_times", []) if t > 1.0]
        if n == 0 and late: cues.append(("pop.mp3", late[0], 0.35))
    for s in secs:
        if s["type"] == "list": cues.append(("click-soft.mp3", word_t(words, s["items"][0][1], s["lines"]) - LEAD, 0.55))
        if s["type"] == "statement" and s.get("big"): cues.append(("impact-bass-1.mp3", word_t(words, s["big"][1], s["lines"]) - LEAD, 0.28))
    cues = [(f, t, v * STYLE["sfx_volume"]) for f, t, v in cues][:int(STYLE["max_sfx"])]
    ain = ["-i", voice]; fc = f"[0:a]aresample=48000,apad=whole_dur={D}[v0];"; labs = "[v0]"
    for k, (f, t, vol) in enumerate(cues):
        ain += ["-i", SFX + f]; ms = int(max(0, t) * 1000)
        fc += f"[{k + 1}:a]aresample=48000,adelay={ms}|{ms},volume={vol}[s{k}];"; labs += f"[s{k}]"
    n_in, fade = len(cues) + 1, 0.8
    if music:
        mi, mf, vl, bl = music_chain(music, voice, D, len(cues) + 1, "[v0]")
        ain += mi; fc += mf; labs = labs.replace("[v0]", vl) + bl; n_in += 1; fade = 1.0
    fc += f"{labs}amix=inputs={n_in}:normalize=0:duration=first,atrim=0:{D},afade=t=out:st={D - fade}:d={fade}[a]"
    run(["ffmpeg", "-y", "-v", "error", *ain, "-filter_complex", fc, "-map", "[a]", "-ac", "2", f"{wd}/mix.wav"])
    m = subprocess.run(["ffmpeg", "-i", f"{wd}/mix.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    lim = 10 ** (limit_db / 20)
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
          f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,alimiter=limit={lim:.3f}:level=false,aresample=48000")
    run(["ffmpeg", "-y", "-v", "error", "-i", f"{wd}/mix.wav", "-af", af, f"{wd}/master.wav"])
    return cues


# ---------- 6. card layer (post screenshots), rendered frame by frame ----------
def ss(x):
    x = min(1, max(0, x)); return x * x * (3 - 2 * x)


def bump_shape(x):
    return 0.0 if x < 0 else (x / 0.08 if x < 0.08 else max(0.0, 1 - (x - 0.08) / 0.27))


def cards_frames(brief, words, secs, posts, D):
    post_secs = [s for s in secs if s["type"] == "post"]
    plan = []
    for n, s in enumerate(post_secs):
        fin = None if n == 0 else s["t0"] - 0.12
        fout = (post_secs[n + 1]["t0"] - 0.12) if n + 1 < len(post_secs) else s["t1"] - 0.2
        im = Image.open(posts[s["post"]]["png"]).convert("RGB"); states = [im]; cur = im.convert("RGBA")
        for _, text in s["hl_times"]:   # one image per number of highlights drawn so far
            ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(ov)
            for r in posts[s["post"]]["boxes"][text]:
                dr.rectangle([r['x'] - 10, r['y'] - 5, r['x'] + r['w'] + 10, r['y'] + r['h'] + 5], fill=(255, 215, 0, 77))
            cur = Image.alpha_composite(cur, ov); states.append(cur.convert("RGB"))
        plan.append(dict(states=states, hl=[t for t, _ in s["hl_times"]], bumps=s["bumps"], t0=(fin or 0), fin=fin, fout=fout,
                         off=300 if n == 0 else 260))
    for f in range(int(round(D * FPS))):
        t = f / FPS; frame = Image.new("RGB", (W_, H_), BG)
        for c in plan:
            if c["fin"] is not None and t < c["fin"]: continue
            a = ss((t - c["fin"]) / 0.25) if c["fin"] is not None else 1.0
            a *= 1 - ss((t - c["fout"]) / 0.25)
            if a <= 0: continue
            im = c["states"][sum(1 for th in c["hl"] if th <= t)]
            z = min(ZMAX, 1 + 0.0015 * max(0, t - c["t0"]) + 0.06 * max([bump_shape(t - tb) for tb in c["bumps"]] or [0]))
            w = int(round(BASE * z / 2)) * 2; h = int(round(im.height * w / im.width))
            sc = im.resize((w, h), Image.LANCZOS)
            cy = (H_ - im.height * BASE / im.width) / 2 - c["off"] + im.height * BASE / im.width / 2   # scale about the card's centre
            X = int(round((W_ - w) / 2)); Y = int(round(cy - h / 2))
            if a >= 0.999: frame.paste(sc, (X, Y))
            else: frame.paste(Image.blend(frame.crop((X, Y, X + w, Y + h)), sc, a), (X, Y))
        yield frame.tobytes()


# ---------- 7. checks ----------
def checks(brief, out, ass, shot_end, rows=(130, 1300), dur_range=(25, 32), label="screenshots in frame", skip=(), min_dur=None):
    rep, ok = [], True
    from faster_whisper import WhisperModel
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    segs, _ = WhisperModel("small.en", device="cpu", compute_type="int8").transcribe(np.frombuffer(raw, np.float32), beam_size=5)
    heard = " ".join(s.text.strip() for s in segs)
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ").replace("'", "")).split()
    a, b = norm(" ".join(brief["lines"])), norm(heard)
    diffs = [d for d in difflib.ndiff(a, b) if d[0] in "+-"]
    same_letters = "".join(a) == "".join(b)
    ratio = difflib.SequenceMatcher(None, "".join(a), "".join(b)).ratio()
    banned_audio = [w for w in brief.get("banned", []) if w.lower() in " ".join(b)]
    cap_text = ass.lower(); banned_caps = [w for w in brief.get("banned", []) if w.lower() in cap_text]
    c1 = (same_letters or ratio >= 0.97) and not banned_audio and not banned_caps
    rep += [f"CHECK 1 words: {'PASS' if c1 else 'FAIL'}", f"  heard: {heard}",
            f"  word diffs (spelling/spacing only if letters match): {diffs}  letters identical: {same_letters}  similarity: {ratio:.3f}",
            f"  banned words in audio: {banned_audio or 'none'}  in captions: {banned_caps or 'none'}"]
    ok &= c1
    margins = []
    t, end = 0.0, shot_end
    while t < end:
        if any(a0 - 0.3 <= t <= a1 + 0.3 for a0, a1 in skip):
            t += 0.5; continue
        fr = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", out, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                          capture_output=True).stdout, np.uint8).reshape(H_, W_, 3).astype(int)
        reg = fr[rows[0]:rows[1]]
        cols = np.where((np.abs(reg - np.array(BG)).sum(2) > 12).sum(0) > 40)[0]
        txt = np.where((reg.mean(2) > 150).sum(0) > 0)[0]
        if len(cols): margins.append((round(t, 1), cols.min(), W_ - 1 - cols.max(), txt.min() if len(txt) else 999, W_ - 1 - txt.max() if len(txt) else 999))
        t += 0.5
    bad = [m for m in margins if m[1] < 60 or m[2] < 60]
    if shot_end <= 0:
        rep += [f"CHECK 2 {label}: n/a (no screenshot)"]
    else:
        c2 = bool(margins) and not bad
        rep += [f"CHECK 2 {label}: {'PASS' if c2 else 'FAIL'}  ({len(margins)} frames every 0.5 s)"]
        if margins:
            rep += [f"  min card margin L/R: {min(m[1] for m in margins)}/{min(m[2] for m in margins)} px (need >= 60)  min text margin L/R: {min(m[3] for m in margins)}/{min(m[4] for m in margins)} px",
                    f"  frames under 60 px: {bad or 'none'}"]
        ok &= c2
    pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", out]))
    vs = [s for s in pr["streams"] if s["codec_type"] == "video"][0]; dur = float(pr["format"]["duration"])
    eb = subprocess.run(["ffmpeg", "-i", out, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)[-1]); TP = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", eb)[-1])
    ys = [float(l.split("=")[1]) for l in subprocess.run(["ffmpeg", "-i", out, "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-an", "-f", "null", "-"],
                                                          capture_output=True, text=True).stdout.splitlines() if "YAVG" in l]
    c3 = (vs["width"], vs["height"]) == (1080, 1920) and vs["r_frame_rate"] == "30/1" and (STYLE["min_seconds"] if min_dur is None else min_dur) <= dur <= 59 and -15 <= I <= -13 and TP < -1.0 and min(ys) >= 8
    rep += [f"CHECK 3 file: {'PASS' if c3 else 'FAIL'}",
            f"  {vs['width']}x{vs['height']} {vs['r_frame_rate']} fps, {dur:.2f} s (recipe {dur_range[0]}-{dur_range[1]} s{'' if dur_range[0] <= dur <= dur_range[1] else ': OUTSIDE, flag to Ben'}), "
            f"minimum {STYLE['min_seconds'] if min_dur is None else min_dur} s, loudness {I} LUFS, true peak {TP} dBTP (need < -1), frame 1 luma {ys[0]:.1f}, darkest frame {min(ys):.1f} (need >= 8)"]
    ok &= c3
    return ok, rep, TP


def hook_gate(out, voice, voice_offset=0.0, text_rows=(930, 1290), skip_rows=((0, 110), (1300, 1490))):
    """Check 5, the hook gate (rules from the free247editor research): speech starts within 0.15 s; hook text is on
    frame 1; something changes on screen by 1.0 s; nothing sits still longer than 2.8 s. skip_rows are bands that do not
    count as a visual change (the AI label, the word captions)."""
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", voice, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                     capture_output=True).stdout, np.float32)
    win = x[:len(x) // 160 * 160].reshape(-1, 160); loud = np.where(np.sqrt((win ** 2).mean(1)) > 0.02)[0]
    onset = voice_offset + (loud[0] / 100 if len(loud) else 99)
    f0 = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                                      capture_output=True).stdout, np.uint8).reshape(H_, W_)
    text_px = int((f0[text_rows[0]:text_rows[1]] > 200).sum())
    raw = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vf", "fps=10,scale=90:160,format=gray", "-f", "rawvideo", "-"],
                                       capture_output=True).stdout, np.uint8).reshape(-1, 160, 90).astype(np.int16)
    keep = np.ones(160, bool)
    for r0, r1 in skip_rows: keep[r0 // 12:(r1 + 11) // 12] = False
    frac = (np.abs(np.diff(raw[:, keep, :], axis=0)) > 10).mean(axis=(1, 2))
    ev = [(i + 1) / 10 for i in np.where(frac > GATE_THR)[0]]
    dur = len(raw) / 10; pts = [0.0] + ev + [dur]
    gaps = [(round(b - a, 1), round(a, 1)) for a, b in zip(pts, pts[1:])]; worst = max(gaps)
    first = ev[0] if ev else 99
    c = onset <= 0.15 and text_px >= 3000 and first <= 1.0 and worst[0] <= 2.8
    return c, [f"CHECK 5 hook gate: {'PASS' if c else 'FAIL'}",
               f"  speech starts at {onset:.2f} s (need <= 0.15)  hook text on frame 1: {'yes' if text_px >= 3000 else 'NO'} ({text_px} bright px)",
               f"  first visual change at {first:.1f} s (need <= 1.0)  longest still stretch {worst[0]} s from {worst[1]} s (need <= 2.8)  changes: {len(ev)} in {dur:.1f} s"]


GATE_THR = 0.004


def gemini_check(out, brief_path, args, rep):
    """Check 4 (paid, about $0.01): Gemini watches and listens. Skipped with --no-gemini."""
    if "--no-gemini" in args:
        rep.append("CHECK 4 Gemini watch + listen: skipped (--no-gemini)"); return True
    r = subprocess.run([sys.executable, os.path.join(HERE, "gemini_review.py"), out, brief_path], capture_output=True, text=True)
    rep += (r.stdout.strip() or f"CHECK 4 Gemini watch + listen: ERROR {r.stderr.strip()[-300:]}").splitlines()
    return r.returncode == 0


def main():
    brief_path, wd = sys.argv[1], sys.argv[2]
    args = sys.argv[3:]
    os.makedirs(wd, exist_ok=True)
    brief = json.load(open(brief_path)); load_style(args)
    name = f"CODE_REEL_{brief['topic']}_{brief['date']}"
    out, ass_path = f"{wd}/{name}.mp4", f"{wd}/{name}.ass"
    norm_sections(brief)
    posts = posts_step(brief, wd)
    if "--voice" in args:
        voice = args[args.index("--voice") + 1]; words = json.load(open(args[args.index("--words") + 1]))
    else:
        voice, words = voice_step(brief, wd)
    voice, words = prep_voice(voice, words, wd)
    secs, D = timeline(brief, words, ffdur(voice))
    plan_events(secs, words)
    music = args[args.index("--music") + 1] if "--music" in args else None
    ass_step(brief, words, secs, posts, D, ass_path)
    for limit in (-2.0, -2.5, -3.0):
        cues = audio_step(voice, words, secs, D, wd, limit, music=music)
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W_}x{H_}", "-r", str(FPS), "-i", "-",
                                "-i", f"{wd}/master.wav", "-filter_complex", f"[0:v]subtitles={ass_path}:fontsdir=/usr/share/fonts,format=yuv420p[v]",
                                "-map", "[v]", "-map", "1:a", "-t", str(D), "-c:v", "libx264", "-preset", "slow", "-crf", "20",
                                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        for fb in cards_frames(brief, words, secs, posts, D): enc.stdin.write(fb)
        enc.stdin.close(); enc.wait()
        ok, rep, TP = checks(brief, out, open(ass_path).read(), max(s["t1"] for s in secs if s["type"] == "post"))
        if TP < -1.0: break
        print(f"true peak {TP} dBTP, lowering the limiter and re-rendering")
    run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "fps=2,scale=216:-2,tile=8x8", "-frames:v", "1", f"{wd}/{name}-sheet-2fps.jpg"])
    g_ok, g_rep = hook_gate(out, voice)
    ok &= g_ok; rep += g_rep
    ok &= gemini_check(out, brief_path, args, rep)
    rep.insert(0, f"{name}.mp4  sound effects: {[c[0] for c in cues]}  style: {STYLE_INFO['path'] or 'defaults'} ({STYLE_INFO['rules']} rules)")
    open(f"{wd}/{name}-checks.txt", "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
