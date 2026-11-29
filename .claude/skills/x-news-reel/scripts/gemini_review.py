#!/usr/bin/env python3
"""Check 4: Gemini watches and listens to a finished reel and audits it (paid, about $0.004-0.04 a reel).

Usage:
  python gemini_review.py REEL.mp4 BRIEF.json [--model gemini-3.8-flash]

Sends a 360x640, 15 fps proxy of the reel inline (the session proxy refuses inline video over about 2 MB) to the
Gemini API (key injected by the session proxy as x-goog-api-key). Asks for: what it hears vs the script, audio
problems (clicks, cut-off words, a bad splice, effects too loud), on-screen problems (cut-off text, text over
text, a caption that does not match the voice), sensitive content (real faces beyond credited screenshots, plates,
phone numbers, brands, AI-invented text, political or legal risk) and a PASS / FAIL verdict.
Writes REEL-gemini.json and REEL-gemini.txt; exits 1 on FAIL.
"""
import base64, json, os, subprocess, sys, tempfile, urllib.request

PROMPT = """You are the final QA reviewer for a short vertical social video. Watch AND listen to the whole video.
The voice is an AI clone of the creator; that is expected and labelled. Screenshots of public posts or broadcasts
with an on-screen credit are expected.

The script the voice must say, word for word:
<<SCRIPT>>

Answer as JSON with exactly these keys:
- "heard": what the voice says, verbatim.
- "words_match": true if the voice says the script word for word (ignore punctuation), else false.
- "word_problems": list of differences, mispronunciations or unclear words, with times.
- "audio_problems": list of clicks, pops, cut-off words, an audible splice, unnatural pauses, distortion, or sound
  effects / music too loud against the voice, with times. Empty list if none.
- "visual_problems": list of text cut off at the frame edge, text overlapping other text or a screenshot, captions
  that do not match what is said at that moment, flicker, black or empty frames, with times. Empty list if none.
- "sensitive": list of anything a publisher should check: identifiable faces of real people (say whether they are
  inside a credited screenshot), licence plates, phone numbers, brand logos, AI-invented text, claims that could be
  defamatory, political content. Empty list if none.
- "hook": one sentence on whether the first 2 seconds would stop a scroll, and why.
- "verdict": "PASS" if words_match is true and there are no audio or visual problems a viewer would notice, else "FAIL".
- "summary": two sentences.
"""


def main():
    reel, brief_path = sys.argv[1], sys.argv[2]
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "gemini-3.8-flash"
    brief = json.load(open(brief_path))
    with tempfile.TemporaryDirectory() as td:
        proxy = os.path.join(td, "proxy.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", reel, "-vf", "scale=360:640,fps=15", "-c:v", "libx264", "-crf", "30",
                        "-preset", "veryfast", "-c:a", "aac", "-b:a", "64k", "-ac", "1", proxy], check=True)
        data = open(proxy, "rb").read()
    if len(data) > 2_000_000:
        raise SystemExit(f"proxy is {len(data) / 1e6:.1f} MB; over the ~2 MB inline limit (shorten or lower crf)")
    body = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(data).decode()}},
        {"text": PROMPT.replace("<<SCRIPT>>", " ".join(brief["lines"]))}]}],
        "generationConfig": {"response_mime_type": "application/json", "temperature": 0.2}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Gemini HTTP {e.code}: {e.read()[:400]!r}")
    text = d["candidates"][0]["content"]["parts"][0]["text"]
    r = json.loads(text); u = d.get("usageMetadata", {})
    base = os.path.splitext(reel)[0]
    json.dump({"model": model, "usage": u, "review": r}, open(base + "-gemini.json", "w"), indent=1)
    lines = [f"CHECK 4 Gemini watch + listen ({model}): {r.get('verdict')}",
             f"  heard: {r.get('heard')}",
             f"  words match: {r.get('words_match')}  word problems: {r.get('word_problems') or 'none'}",
             f"  audio problems: {r.get('audio_problems') or 'none'}",
             f"  visual problems: {r.get('visual_problems') or 'none'}",
             f"  sensitive (for the publisher to check): {r.get('sensitive') or 'none'}",
             f"  hook: {r.get('hook')}",
             f"  summary: {r.get('summary')}",
             f"  tokens: in {u.get('promptTokenCount')}, out {u.get('candidatesTokenCount')}, thinking {u.get('thoughtsTokenCount', 0)}"]
    open(base + "-gemini.txt", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(0 if r.get("verdict") == "PASS" else 1)


if __name__ == "__main__":
    main()
