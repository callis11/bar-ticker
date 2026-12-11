#!/usr/bin/env python3
"""Voice timing: when each word of a song is sung in THIS video, worked out from the video's own sound.

  1. the music is taken away so only the singer is left (Demucs),
  2. a speech model listens to the singer, 50 times a second, and says how likely each letter is (wav2vec2),
  3. the known lyrics are laid over that, letter by letter, the one way that fits best from start to finish.

Nothing here depends on a lyrics site's timing, on captions or on a karaoke version: only on the words themselves.
Every line also gets a score for how sure the fit is, so a song is only trusted when nearly every line is solid.

Slow (minutes a song), so the word finder runs it overnight, as its own program:
    python voicealign.py <video> <lyrics.json> <out.json> [models folder]
lyrics.json = ["first line", "second line", ...]; out.json = {"lines": [...], "secs": {...}} (see align_song).
Steps 1 and 2 need torch, demucs and transformers; step 3 is plain numpy (tested on its own with made-up sound).
"""
import json
import os
import re
import subprocess
import sys
import time

import numpy as np

RATE = 16000                                  # what the listening model wants
FRAME = 0.02                                  # it answers 50 times a second
HEARD = 0.25                                  # a letter counts as heard when the model gives it at least this much
LISTENER = "facebook/wav2vec2-base-960h"
SEPARATOR = "htdemucs"
HIDE = 0x08000040 if os.name == "nt" else 0   # no window, idle priority


def ffmpeg_bin():
    for a in sys.argv[1:]:
        if a.startswith("--ffmpeg="):
            return a.split("=", 1)[1]
    return os.environ.get("FFMPEG", "ffmpeg")


def decode(path, rate, channels):
    """The video's sound as floats, shape (channels, samples)."""
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-vn", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                         **({"creationflags": HIDE} if HIDE else {})).stdout
    a = np.frombuffer(raw, dtype=np.float32)
    return a[: len(a) // channels * channels].reshape(-1, channels).T.copy()


# ---------- 1. only the singer ----------
def separate(path):
    """The singer alone, mono at 16 kHz. Demucs splits the song into drums, bass, other and vocals; we keep vocals."""
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    model = get_model(SEPARATOR)
    model.eval()
    wav = torch.from_numpy(decode(path, model.samplerate, 2))
    ref = wav.mean(0)
    wav = (wav - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(model, wav[None], shifts=0, split=True, overlap=0.1, progress=False, device="cpu")[0]
    voc = out[model.sources.index("vocals")].mean(0).numpy()
    n = int(len(voc) * RATE / model.samplerate)               # down to 16 kHz (plain resample: the voice band is far below)
    return np.interp(np.linspace(0, len(voc) - 1, n), np.arange(len(voc)), voc).astype(np.float32)


# ---------- 2. how likely each letter is, 50 times a second ----------
def emissions(voice, chunk=30.0, pad=2.0):
    """(log-probabilities [frames, letters], {letter: column}, blank column). Listened to in 30 s pieces with a little
    extra on each side so nothing is cut mid-word."""
    import torch
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    proc = Wav2Vec2Processor.from_pretrained(LISTENER)
    model = Wav2Vec2ForCTC.from_pretrained(LISTENER)
    model.eval()
    vocab = proc.tokenizer.get_vocab()
    blank = proc.tokenizer.pad_token_id
    step, edge = int(chunk * RATE), int(pad * RATE)
    parts = []
    for a in range(0, len(voice), step):
        lo, hi = max(0, a - edge), min(len(voice), a + step + edge)
        seg = voice[lo:hi]
        seg = (seg - seg.mean()) / (seg.std() + 1e-7)
        with torch.no_grad():
            lp = torch.log_softmax(model(torch.from_numpy(seg)[None]).logits[0], dim=-1).numpy()
        f0 = int(round((a - lo) / RATE / FRAME))
        f1 = f0 + int(round((min(len(voice), a + step) - a) / RATE / FRAME))
        parts.append(lp[f0:f1])
    return np.concatenate(parts).astype(np.float32), vocab, blank


# ---------- 3. lay the lyrics over it (plain numpy) ----------
def tokens_for(lines, vocab):
    """The lyrics as the model's letters: ([column per letter], [(line no., word no.) per letter]). Words are joined by
    the model's word-gap letter. Anything it can't spell (numbers, symbols) is left out."""
    up = any(k.isalpha() and k.isupper() for k in vocab)
    gap = vocab.get("|")
    toks, owner = [], []
    for li, line in enumerate(lines):
        words = re.sub(r"[^a-z' ]+", " ", str(line).lower().replace("’", "'")).split()
        for wi, w in enumerate(words):
            ids = [vocab[c.upper() if up else c] for c in w if (c.upper() if up else c) in vocab]
            if not ids:
                continue
            if toks and gap is not None:
                toks.append(gap)
                owner.append((-1, -1))
            toks += ids
            owner += [(li, wi)] * len(ids)
    return toks, owner


def viterbi(E, toks, blank, window=None):
    """The best way to spend the frames on the letters, in order (CTC forced alignment): for each letter, the frames
    it sits on -> [(first frame, last frame, mean probability)] per letter. None if the lyrics can't fit.
    window = [(first frame, last frame) per letter]: where each letter is allowed to be (a rough idea of the timing
    keeps one badly heard stretch from dragging its neighbors far away)."""
    T, S = E.shape[0], len(toks)
    if S == 0 or T < S:
        return None
    y = np.asarray(toks)
    st = np.full(2 * S + 1, blank)
    st[1::2] = y                                              # blank, y1, blank, y2, ... blank
    skip = np.zeros(2 * S + 1, dtype=bool)                    # may jump over the blank between two different letters
    skip[3::2] = y[1:] != y[:-1]
    NEG = np.float32(-1e30)
    cur = np.full(2 * S + 1, NEG, dtype=np.float32)
    cur[0], cur[1] = E[0, blank], E[0, st[1]]
    back = np.zeros((T, 2 * S + 1), dtype=np.uint8)
    lo = hi = None
    if window is not None:
        w = np.asarray(window, dtype=np.int64)
        lo, hi = np.zeros(2 * S + 1, dtype=np.int64), np.full(2 * S + 1, T, dtype=np.int64)
        lo[1::2], hi[1::2] = w[:, 0], w[:, 1]
        lo[2::2], hi[0:-1:2] = w[:, 0], w[:, 1]                # a gap may sit anywhere between its two letters' limits
        cur[lo > 0] = NEG
    for t in range(1, T):
        a = cur
        b = np.concatenate(([NEG], cur[:-1]))
        c = np.where(skip, np.concatenate(([NEG, NEG], cur[:-2])), NEG)
        best = np.maximum(np.maximum(a, b), c)
        back[t] = np.where(best == a, 0, np.where(best == b, 1, 2))
        cur = best + E[t, st]
        if lo is not None:
            cur[(t < lo) | (t > hi)] = NEG
    s = 2 * S if cur[2 * S] >= cur[2 * S - 1] else 2 * S - 1
    if cur[s] <= NEG / 2:
        return None
    path = np.empty(T, dtype=np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = s
        s -= int(back[t, s])
    spans = [None] * S
    P = np.exp(E[np.arange(T), st[path]])
    on = np.nonzero(path % 2 == 1)[0]
    for t in on:
        k = path[t] // 2
        if spans[k] is None:
            spans[k] = [t, t, P[t], 1]
        else:
            spans[k][1] = t
            spans[k][2] += P[t]
            spans[k][3] += 1
    return [(sp[0], sp[1], sp[2] / sp[3]) if sp else None for sp in spans]


def lines_from(spans, owner, lines):
    """Per lyric line: {"t": start, "end": end, "conf": 0..1 how sure, "words": [[start, end], ...]} (seconds).
    A line the model couldn't spell at all has t = None."""
    out = [{"t": None, "end": None, "conf": 0.0, "words": [], "_p": []} for _ in lines]
    for sp, (li, wi) in zip(spans, owner):
        if li < 0 or sp is None:
            continue
        o = out[li]
        a, b = round(sp[0] * FRAME, 2), round((sp[1] + 1) * FRAME, 2)
        if o["t"] is None:
            o["t"] = a
        o["end"] = b
        o["_p"].append(sp[2])
        while len(o["words"]) <= wi:
            o["words"].append(None)
        if o["words"][wi] is None:
            o["words"][wi] = [a, b]
        else:
            o["words"][wi][1] = b
    for o in out:
        p = o.pop("_p")
        o["conf"] = round(float(np.mean(np.asarray(p) >= HEARD)), 3) if p else 0.0   # the share of its letters that were heard
        for k in ("t", "end"):
            o[k] = None if o[k] is None else float(o[k])
        o["words"] = [[float(a), float(b)] for a, b in (w for w in o["words"] if w)]
    return out


def heard(res):
    """How much of the song was heard: the middle line's share of letters heard."""
    c = sorted(r["conf"] for r in res if r["t"] is not None)
    return c[len(c) // 2] if c else 0.0


ALT = {}


def align_lyrics(E, vocab, blank, lines, rough=None, slack=20.0):
    """Two tries, the better-heard one wins: the lyrics laid over the whole song with no hints, and (when a rough
    timing is known: rough = [seconds per line or None]) each line kept within `slack` seconds of it.
    Returns (lines, which try: "free" or "near")."""
    toks, owner = tokens_for(lines, vocab)
    T = E.shape[0]
    tries = []
    sp = viterbi(E, toks, blank)
    if sp is not None:
        tries.append((lines_from(sp, owner, lines), "free"))
    if rough and any(r is not None for r in rough):
        known = [(i, r) for i, r in enumerate(rough) if r is not None]
        def near(li):
            return min(known, key=lambda x: abs(x[0] - li))[1] if rough[li] is None else rough[li]
        win = []
        for li, _ in owner:
            if li < 0:
                win.append(win[-1] if win else (0, T))
                continue
            win.append((max(0, int((near(li) - slack) / FRAME)), min(T, int((near(li) + slack + 12) / FRAME))))
        sp = viterbi(E, toks, blank, win)
        if sp is not None:
            tries.append((lines_from(sp, owner, lines), "near"))
    if not tries:
        return None, None
    best = max(tries, key=lambda x: heard(x[0]))
    ALT.clear()
    for res, how in tries:
        if how != best[1]:
            ALT.update(how=how, heard=heard(res), t=[r["t"] for r in res])   # the try that lost: kept for the scorecard
    return best


def align_song(path, lines, rough=None, threads=None):
    """{"lines": [{"t", "end", "conf", "words"}], "how": "free"/"near", "heard": 0..1, "secs": {...}, "frames": n}"""
    import torch
    torch.set_num_threads(max(1, threads or (os.cpu_count() or 4) - 1))
    t0 = time.time()
    voice = separate(path)
    t1 = time.time()
    E, vocab, blank = emissions(voice)
    t2 = time.time()
    res, how = align_lyrics(E, vocab, blank, lines, rough)
    if res is None:
        return {"error": "the lyrics don't fit this video's length"}
    return {"lines": res, "how": how, "heard": heard(res), "frames": int(E.shape[0]), "alt": dict(ALT),
            "secs": {"separate": round(t1 - t0, 1), "listen": round(t2 - t1, 1), "align": round(time.time() - t2, 1)}}


# ---------- 4. no lyrics anywhere: write the words down ourselves ----------
WRITER = "openai/whisper-small"               # speech to text; ~1 GB download the first time


def cut_line(words, most=8):
    """A long run of words -> lines of at most `most` words, cut after a comma or full stop where there is one."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        left = len(words) - i - 1
        stop = w[-1:] in ".?!" or (w[-1:] in ",;" and len(cur) >= 4)
        if left and ((stop and len(cur) >= 3 and left >= 2) or len(cur) >= most):
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) == 1 and len(out[-1]) < most:     # never a line of one leftover word
            out[-1].extend(cur)
        else:
            out.append(cur)
    return out


def tidy_heard(chunks, most=8):
    """Whisper's pieces -> [[seconds, "line"]]: empty and non-sung bits dropped ("[Music]", "Thank you for watching"),
    a word said over and over ("oh, oh, oh" a hundred times: it does that over a held note) cut to three, the same
    line 4+ times in a row dropped, long pieces cut into lines with their share of the piece's time."""
    junk = re.compile(r"^\W*$|^[\[\(].*[\]\)]$|thank(s| you) for watching|subscribe|subtitles? by|amara\.org", re.I)
    out, last, run = [], "", 0
    for c in chunks:
        ts = c.get("timestamp") or (None, None)
        x = re.sub(r"\s+", " ", re.sub(r"[♪♫♬]", " ", c.get("text") or "")).strip()
        if ts[0] is None or junk.search(x):
            continue
        w, n_all = [], len(x.split())
        for word in x.split():                                # "oh, oh, oh, oh, oh..." -> "oh, oh, oh"
            k = re.sub(r"\W", "", word.lower())
            if len(w) >= 3 and all(re.sub(r"\W", "", y.lower()) == k for y in w[-3:]):
                continue
            w.append(word)
        key = re.sub(r"[^a-z0-9 ]", "", " ".join(w).lower())
        run = run + 1 if key == last else 0
        last = key
        if run >= 3 or not w:                                 # a 4th identical line in a row: not singing
            continue
        end = ts[1] if ts[1] is not None and ts[1] > ts[0] else ts[0] + 4
        if n_all > 2 * len(w):                                # most of the piece was the repeat: its timing means nothing
            end = min(end, ts[0] + 0.6 * len(w) + 2)
        at = 0
        for part in cut_line(w, most):
            out.append([round(float(ts[0]) + at * (end - ts[0]) / len(w), 2), " ".join(part).rstrip(",;")])
            at += len(part)
    return out


RAW = []                                      # what Whisper said before tidying (saved, so the tidying can be redone without listening again)


def write_down(voice):
    """The words the singer sings, heard from the isolated voice: [[rough seconds, "line"], ...]."""
    from transformers import pipeline
    asr = pipeline("automatic-speech-recognition", model=WRITER, chunk_length_s=30, stride_length_s=5, device="cpu")
    r = asr({"raw": voice, "sampling_rate": RATE}, return_timestamps=True,
            generate_kwargs={"language": "en", "task": "transcribe"})
    RAW[:] = [{"timestamp": list(c.get("timestamp") or (None, None)), "text": c.get("text")} for c in r.get("chunks") or []]
    return tidy_heard(r.get("chunks") or [])


def hear_song(path, threads=None):
    """A song nobody has lyrics for: isolate the voice, write the words down, then time every word like any song.
    {"heard_lines": [[rough t, text]], "lines": [{"t","end","conf","words"}], "heard": 0..1, "secs": {...}}"""
    import torch
    torch.set_num_threads(max(1, threads or (os.cpu_count() or 4) - 1))
    t0 = time.time()
    voice = separate(path)
    t1 = time.time()
    heard_lines = write_down(voice)
    t2 = time.time()
    if len(heard_lines) < 6:
        return {"error": "couldn't make out enough words", "heard_lines": heard_lines}
    E, vocab, blank = emissions(voice)
    res, how = align_lyrics(E, vocab, blank, [x for _, x in heard_lines], [t for t, _ in heard_lines], slack=8.0)
    if res is None:
        return {"error": "the words heard don't fit the song", "heard_lines": heard_lines}
    return {"heard_lines": heard_lines, "chunks": list(RAW), "lines": res, "how": how, "heard": heard(res), "frames": int(E.shape[0]),
            "secs": {"separate": round(t1 - t0, 1), "write": round(t2 - t1, 1), "align": round(time.time() - t2, 1)}}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--hear" in sys.argv[1:]:                              # voicealign.py --hear video out.json [models dir]
        args.insert(1, "")
    video, lyr, out = args[0], args[1], args[2]
    if len(args) > 3:                                         # keep the models in one known folder (the service runs as SYSTEM)
        os.makedirs(args[3], exist_ok=True)
        os.environ.setdefault("TORCH_HOME", os.path.join(args[3], "torch"))
        os.environ.setdefault("HF_HOME", os.path.join(args[3], "hf"))
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)   # idle priority
        except Exception:
            pass
    threads = next((int(a.split("=", 1)[1]) for a in sys.argv[1:] if a.startswith("--threads=") and a.split("=", 1)[1].isdigit()), None)
    try:
        if not lyr:
            res = hear_song(video, threads)
        else:
            with open(lyr, encoding="utf-8") as f:
                lines = json.load(f)                          # ["line", ...] or [[rough seconds or null, "line"], ...]
            rough = None
            if lines and isinstance(lines[0], list):
                rough, lines = [x[0] for x in lines], [x[1] for x in lines]
            res = align_song(video, lines, rough, threads)
    except Exception as e:
        res = {"error": f"{type(e).__name__}: {e}"[:300]}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f)


if __name__ == "__main__":
    main()
