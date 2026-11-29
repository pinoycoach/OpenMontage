#!/usr/bin/env python3
"""Essay mode: a short line of Nap's text as kinetic slam-text over an optional opener screenshot.

Usage:
  python essay_reel.py BRIEF.json WORKDIR [--voice FILE --words FILE] [--music BED.wav] [--style FILE] [--no-gemini]

Brief (see examples/essay_forgive_brief.json): lines (spoken, word for word), display (one per line, "|" = row
break, same words as the line, may change case), accent (words shown yellow), optional opener {image, credit,
title rows, seconds}, optional hit {line, word} for one low hit, duration (total seconds), banned.
Same voice, loudness and checks as x_news_reel.py.
"""
import json, os, subprocess, sys
from PIL import Image, ImageEnhance
from x_news_reel import STYLE, STYLE_INFO, load_style, ass_col, voice_step, prep_voice, hook_gate, checks, gemini_check, music_chain, ts, ffdur, run, SFX, BG, LEAD, FPS, W_, H_

HDR = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kin,Inter Display Black,112,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,50,50,0,1
Style: Open,Inter Display Black,124,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,2,0,1,0,0,5,50,50,0,1
Style: Lbl,Inter,34,&H00FFFFFF,&H00FFFFFF,&H66000000,&H66000000,0,0,0,0,100,100,0,0,3,9,0,7,42,42,54,1
Style: Src,Inter,28,&H00B0B0B0,&H00B0B0B0,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
TOP, MAXW, TEXT_Y = 260, 960, 1270


def main():
    brief_path, wd = sys.argv[1], sys.argv[2]; args = sys.argv[3:]
    os.makedirs(wd, exist_ok=True)
    brief = json.load(open(brief_path)); bdir = os.path.dirname(os.path.abspath(brief_path)); load_style(args)
    TEXT_Y, acc = int(STYLE["text_y"]), ass_col(STYLE["accent"]); blur = int(STYLE["blur_in"])
    name = f"CODE_REEL_{brief['topic']}_{brief['date']}"; out, ass_path = f"{wd}/{name}.mp4", f"{wd}/{name}.ass"
    if "--voice" in args:
        voice = args[args.index("--voice") + 1]; words = json.load(open(args[args.index("--words") + 1]))
    else:
        voice, words = voice_step(brief, wd)
    voice, words = prep_voice(voice, words, wd)
    op = brief.get("opener"); OFF = op["seconds"] if op else 0.0
    aud = ffdur(voice); D = float(brief.get("duration", round(OFF + aud + 1.5, 2)))
    if OFF + aud + 0.5 > D:
        raise SystemExit(f"voice ({aud:.2f} s) + opener ({OFF} s) does not fit {D} s with a 0.5 s hold; shorten the text or raise duration")
    words = [[w[0], w[1] + OFF, w[2] + OFF, w[3]] for w in words]
    lines = brief["lines"]; starts = [min(w[1] for w in words if w[3] == i) for i in range(len(lines))]
    ends = [(starts[i + 1] if i + 1 < len(lines) else D) for i in range(len(lines))]
    brolls = []   # hybrid: B-roll behind a line, full frame, dimmed, 0.25 s crossfades
    for k, b in enumerate(brief.get("broll", [])):
        t0, t1 = starts[b["line"]] - LEAD, ends[b["line"]]
        clip = os.path.join(bdir, b["clip"]) if b.get("clip") else None
        if not clip:
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "broll.py"), wd, b["query"],
                                f"{t1 - t0 + 0.6:.2f}", str(k)], capture_output=True, text=True)
            if r.returncode: raise SystemExit("B-roll: " + (r.stderr or r.stdout).strip()[-300:])
            clip = r.stdout.splitlines()[0]
        brolls.append({"t0": t0, "t1": t1, "clip": clip, "dim": b.get("dim", STYLE["broll_dim"]), "proc": None})
    ev = []
    for i, txt in enumerate(brief["display"]):
        lw = [w for w in words if w[3] == i]; acc_words = set(brief.get("accent", [[]] * len(lines))[i])
        t0 = starts[i] - LEAD; t1 = (starts[i + 1] - LEAD) if i + 1 < len(lines) else D
        rows = [r.split() for r in txt.split("|")]; k = 0; parts = []
        for r in rows:
            rp = []
            for tok in r:
                ms = 0 if (i == 0 and OFF <= 0.15) else int(max(0, lw[k][1] - LEAD - t0) * 1000); k += 1   # hook: line 0 is whole on frame 1
                col = acc if tok in acc_words else "&HFFFFFF&"
                rp.append(f"{{\\c{col}}}{tok}" if ms == 0 else
                          f"{{\\alpha&HFF&\\blur{blur}\\c{col}\\t({ms},{ms + 1},\\alpha&H00&)\\t({ms},{ms + 160},\\blur0)}}{tok}")
            parts.append(" ".join(rp))
        if k != len(lw):
            raise SystemExit(f"display line {i} has {k} words but line {i} has {len(lw)} spoken words")
        ev.append(f"Dialogue: 4,{ts(t0)},{ts(t1)},Kin,,0,0,0,,{{\\pos(540,{TEXT_Y})\\fscx116\\fscy116\\t(0,170,\\fscx100\\fscy100)}}" + "\\N".join(parts))
    ev.append(f"Dialogue: 6,{ts(0)},{ts(D)},Lbl,,0,0,0,,AI-generated voice")
    sh = None
    if op:
        rows = op["title"]
        title = "\\N".join(rows[:-1] + ["{\\c" + acc + "}" + rows[-1]]) if len(rows) > 1 else rows[0]
        ev.append(f"Dialogue: 4,{ts(0)},{ts(OFF - 0.05)},Open,,0,0,0,,{{\\pos(540,{TEXT_Y})\\fscx135\\fscy135\\t(0,150,\\fscx100\\fscy100)}}{title}")
        sh = Image.open(os.path.join(bdir, op["image"])).convert("RGB")
        w = min(MAXW, sh.width); h = round(sh.height * w / sh.width)   # downscale only, never upscale
        if w != sh.width: sh = sh.resize((w, h), Image.LANCZOS)
        ev.append(f"Dialogue: 6,{ts(0)},{ts(D)},Src,,0,0,0,,{{\\pos(540,{TOP + h + 60})}}{op['credit']}")
    hdr = HDR.replace("Style: Kin,Inter Display Black,112,", f"Style: Kin,Inter Display Black,{STYLE['kinetic_size']},")
    open(ass_path, "w").write(hdr + "\n".join(ev) + "\n")
    # audio: voice + whoosh as the text starts (if opener) + one optional low hit, then the shared loudness chain
    ain = ["-i", voice]; ms_v = int(OFF * 1000)
    fc = f"[0:a]aresample=48000,adelay={ms_v}|{ms_v},apad=whole_dur={D}[v];"; labs = "[v]"; n = 0
    cues = []
    if op: cues.append(("whoosh-short.mp3", OFF - 0.12, 0.22))
    if brief.get("hit"):
        hw = [w for w in words if w[3] == brief["hit"]["line"] and w[0] == brief["hit"]["word"]][0]
        cues.append(("impact-bass-1.mp3", hw[1] - LEAD, 0.28))
    cues = [(f, t, v * STYLE["sfx_volume"]) for f, t, v in cues][:int(STYLE["max_sfx"])]
    for k, (f, t, vol) in enumerate(cues):
        ain += ["-i", SFX + f]; ms = int(max(0, t) * 1000)
        fc += f"[{k + 1}:a]aresample=48000,adelay={ms}|{ms},volume={vol}[s{k}];"; labs += f"[s{k}]"
    n_in, fade = len(cues) + 1, 0.8
    music = args[args.index("--music") + 1] if "--music" in args else None
    if music:
        mi, mf, vl, bl = music_chain(music, voice, D, len(cues) + 1, "[v]")
        ain += mi; fc += mf; labs = labs.replace("[v]", vl, 1) + bl; n_in += 1; fade = 1.0
    fc += f"{labs}amix=inputs={n_in}:normalize=0:duration=first,atrim=0:{D},afade=t=out:st={D - fade}:d={fade}[a]"
    run(["ffmpeg", "-y", "-v", "error", *ain, "-filter_complex", fc, "-map", "[a]", "-ac", "2", f"{wd}/mix.wav"])
    m = subprocess.run(["ffmpeg", "-i", f"{wd}/mix.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    for limit in (-2.0, -2.5, -3.0):
        af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
              f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,alimiter=limit={10 ** (limit / 20):.3f}:level=false,aresample=48000")
        run(["ffmpeg", "-y", "-v", "error", "-i", f"{wd}/mix.wav", "-af", af, f"{wd}/master.wav"])
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W_}x{H_}", "-r", str(FPS), "-i", "-",
                                "-i", f"{wd}/master.wav", "-filter_complex", f"[0:v]subtitles={ass_path}:fontsdir=/usr/share/fonts,format=yuv420p[v]",
                                "-map", "[v]", "-map", "1:a", "-t", str(D), "-c:v", "libx264", "-preset", "slow", "-crf", "19",
                                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        for br in brolls:
            if br["proc"]: br["proc"].kill()
            br["proc"] = None
        for f in range(int(round(D * FPS))):
            t = f / FPS; fr = Image.new("RGB", (W_, H_), BG)
            ba = 0.0
            for br in brolls:   # stream each clip's frames while its line (plus the crossfades) is on screen
                if br["t0"] - 0.25 <= t < br["t1"] + 0.25:
                    if br["proc"] is None:
                        br["proc"] = subprocess.Popen(["ffmpeg", "-v", "error", "-i", br["clip"], "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    raw = br["proc"].stdout.read(W_ * H_ * 3)
                    if len(raw) == W_ * H_ * 3:
                        a_ = min(1, (t - br["t0"] + 0.25) / 0.25, (br["t1"] + 0.25 - t) / 0.25); ba = max(ba, a_)
                        clipf = ImageEnhance.Brightness(Image.frombytes("RGB", (W_, H_), raw)).enhance(br["dim"])
                        fr = Image.blend(fr, clipf, max(0, a_))
            if sh is not None and ba < 0.999:   # full brightness during the opener, then 45% under the text; hidden under B-roll
                x = min(1, max(0, (t - OFF) / 0.3)); x = x * x * (3 - 2 * x); b = (1 - (1 - STYLE["screenshot_dim"]) * x) * (1 - ba)
                pos = ((W_ - sh.width) // 2, TOP)
                shot = ImageEnhance.Brightness(sh).enhance(b) if b < 0.999 else sh
                fr.paste(Image.blend(fr.crop((pos[0], pos[1], pos[0] + sh.width, pos[1] + sh.height)), shot, 1 - ba) if ba > 0 else shot, pos)
            enc.stdin.write(fr.tobytes())
        enc.stdin.close(); enc.wait()
        rows = (TOP - 10, TOP + (sh.height if sh is not None else 0) + 10)
        ok, rep, TP = checks(brief, out, open(ass_path).read(), D if sh is not None else 0, rows=rows,
                             dur_range=(D - 0.1, D + 0.1), label="opener screenshot in frame", min_dur=STYLE["min_seconds_essay"],
                             skip=[(br["t0"], br["t1"]) for br in brolls])
        if TP < -1.0: break
        print(f"true peak {TP} dBTP, lowering the limiter and re-rendering")
    run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "fps=2,scale=270:-2,tile=6x6", "-frames:v", "1", f"{wd}/{name}-sheet-2fps.jpg"])
    g_ok, g_rep = hook_gate(out, voice, voice_offset=OFF, text_rows=(TEXT_Y - 260, TEXT_Y + 260), skip_rows=((0, 110),))
    ok &= g_ok; rep += g_rep
    ok &= gemini_check(out, brief_path, args, rep)
    rep.insert(0, f"{name}.mp4  essay mode, {D} s, sound effects: {[c[0] for c in cues]}  style: {STYLE_INFO['path'] or 'defaults'} ({STYLE_INFO['rules']} rules)")
    open(f"{wd}/{name}-checks.txt", "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
