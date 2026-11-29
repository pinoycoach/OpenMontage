#!/usr/bin/env python3
"""Make one instrumental music bed with Lyria 3.5 on the Gemini API (paid: $0.08 a song; show the cost first).

Usage:
  python music.py OUT.wav "prompt"            (or a preset name: news, essay)

Lyria terms (read 2026-11-07, see lumina-photography docs/LICENCES_omni-lyria.md): commercial use of the song is
not addressed; every song carries an inaudible SynthID watermark. Prompts naming artists or lyrics are blocked.
"""
import base64, json, sys, time, urllib.request

B = "https://generativelanguage.googleapis.com/v1beta/interactions"
PRESETS = {
    "news": ("An original instrumental piece at 100 BPM in 4/4 with a curious, forward-moving feel. A muted kick and soft clicky "
             "percussion from the first beat, a pulsing round synth bass, light airy pads above. Even and steady from start to end, "
             "with space in the middle for a talking voice. Instrumental only, no singing, no spoken words."),
    "essay": ("An original instrumental slow, solemn ambient bed at exactly 70 BPM. Low warm piano notes and a soft sustained string "
              "pad from the first second, no percussion, quiet and reflective, a feeling of memory and weight. No build, no drop, no "
              "tempo change. Very sparse so a spoken voice sits clearly on top. No vocals, no voice samples, no lyrics."),
}


def call(method, url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method=method,
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))


def main():
    out, prompt = sys.argv[1], sys.argv[2]
    prompt = PRESETS.get(prompt, prompt)
    it = call("POST", B, {"model": "lyria-3.5", "input": prompt, "response_format": {"type": "audio", "mime_type": "audio/wav"}})
    n = 0
    while it.get("status") in ("in_progress", "queued") and n < 60:
        time.sleep(8); n += 1; it = call("GET", f"{B}/{it['id']}")
    data = (it.get("output_audio") or {}).get("data")
    for st in it.get("steps") or []:
        for c in st.get("content") or []:
            if c.get("type") == "audio" and c.get("data"): data = c["data"]
    if not data:
        raise SystemExit("NO AUDIO: " + json.dumps({k: v for k, v in it.items() if k != "steps"})[:600])
    open(out, "wb").write(base64.b64decode(data.split(",")[-1]))
    json.dump({"model": "lyria-3.5", "prompt": prompt, "id": it.get("id"), "cost_usd": 0.08}, open(out + ".json", "w"), indent=1)
    print("ok", out)


if __name__ == "__main__":
    main()
