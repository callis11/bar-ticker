"""Bar Karaoke: the heavy word work on a rented graphics card (RunPod serverless, queue worker).

Started by the endpoint's command, which installs what the image lacks and fetches this file from GitHub.
For now it answers one kind of job, the speed test:

    {"input": {"speedtest": true, "secs": 210}}

which runs the three heavy steps of voice timing (isolate the voice, listen for letters, write the words down) on
made-up sound of that length and reports how long each took on this card. Real songs come next (see HANDOFF.md,
item 20); the steps and model names here are the same ones karaoke-pc/voicealign.py uses on the karaoke PC.
"""
import os
import time

T_START = time.time()
import runpod

try:                                          # anything wrong with the machine's setup is reported in the job's answer,
    import numpy as np                        # not lost in a crashed worker
    import torch
    SETUP_ERROR = ""
except Exception:
    import traceback
    SETUP_ERROR = traceback.format_exc()
    torch = np = None

SEPARATOR = "htdemucs"
LISTENER = "facebook/wav2vec2-base-960h"
WRITER = "openai/whisper-small"
RATE = 16000
DEV = "cuda" if torch is not None and torch.cuda.is_available() else "cpu"
M = {}                                        # models, loaded once per worker
LOAD = {}                                     # seconds each took to load (download included on a fresh worker)


def model(name):
    if name in M:
        return M[name]
    t = time.time()
    if name == "separator":
        from demucs.pretrained import get_model
        m = get_model(SEPARATOR)
        m.eval()
        m.to(DEV)
    elif name == "listener":
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        m = (Wav2Vec2Processor.from_pretrained(LISTENER), Wav2Vec2ForCTC.from_pretrained(LISTENER).eval().to(DEV))
    else:
        from transformers import pipeline
        m = pipeline("automatic-speech-recognition", model=WRITER, chunk_length_s=30, stride_length_s=5,
                     device=0 if DEV == "cuda" else -1)
    M[name], LOAD[name] = m, round(time.time() - t, 1)
    return m


def separate(wav):
    """wav: float32 [2, samples] at the separator's rate -> the voice alone, mono at 16 kHz."""
    from demucs.apply import apply_model
    m = model("separator")
    w = torch.from_numpy(wav)
    ref = w.mean(0)
    w = (w - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(m, w[None], shifts=0, split=True, overlap=0.1, progress=False, device=DEV)[0]
    voc = out[m.sources.index("vocals")].mean(0).cpu().numpy()
    n = int(len(voc) * RATE / m.samplerate)
    return np.interp(np.linspace(0, len(voc) - 1, n), np.arange(len(voc)), voc).astype(np.float32)


def emissions(voice, chunk=30.0, pad=2.0):
    proc, m = model("listener")
    step, edge, frames = int(chunk * RATE), int(pad * RATE), 0
    for a in range(0, len(voice), step):
        lo, hi = max(0, a - edge), min(len(voice), a + step + edge)
        seg = voice[lo:hi]
        seg = (seg - seg.mean()) / (seg.std() + 1e-7)
        with torch.no_grad():
            lp = torch.log_softmax(m(torch.from_numpy(seg)[None].to(DEV)).logits[0], dim=-1).cpu().numpy()
        frames += lp.shape[0]
    return frames


def speedtest(secs):
    sr = model("separator").samplerate
    n = int(secs * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(1)                            # made-up "music": a few moving tones and some noise
    a = sum(np.sin(2 * np.pi * f * t * (1 + 0.02 * np.sin(2 * np.pi * 0.3 * t))) for f in (110, 220, 330, 440, 660)) / 5
    wav = np.stack([a + 0.1 * rng.standard_normal(n), a + 0.1 * rng.standard_normal(n)]).astype(np.float32)
    out = {}
    t0 = time.time(); voice = separate(wav); out["isolate_voice"] = round(time.time() - t0, 2)
    t0 = time.time(); out["frames"] = emissions(voice); out["listen_for_letters"] = round(time.time() - t0, 2)
    t0 = time.time()
    r = model("writer")({"raw": voice, "sampling_rate": RATE}, return_timestamps=True,
                        generate_kwargs={"language": "en", "task": "transcribe"})
    out["write_words_down"] = round(time.time() - t0, 2)
    out["pieces_written"] = len(r.get("chunks") or [])
    return out


def install_log():
    try:
        with open("/tmp/install.log", encoding="utf-8", errors="replace") as f:
            return f.read()[-1500:]
    except OSError:
        return ""


def handler(job):
    """Never lets the worker die on a job: what went wrong comes back as the answer."""
    import traceback
    if (job.get("input") or {}).get("ping"):                 # is the worker up at all? no models touched
        return {"ok": not SETUP_ERROR, "setup_error": SETUP_ERROR[-1500:], "device": DEV, "install_secs": float(os.environ.get("INSTALL_SECS") or 0),
                "torch": getattr(torch, "__version__", None), "install_log": install_log()[-600:]}
    try:
        if SETUP_ERROR:
            raise RuntimeError("setup failed: " + SETUP_ERROR[-800:])
        return work(job)
    except Exception:
        return {"error": traceback.format_exc()[-2500:], "install_log": install_log(), "model_load_secs": dict(LOAD), "device": DEV}


def work(job):
    inp = job.get("input") or {}
    if not inp.get("speedtest"):
        raise ValueError("this worker only runs the speed test for now: send {\"speedtest\": true}")
    secs = float(inp.get("secs") or 210)
    if not 10 <= secs <= 600:
        raise ValueError("secs must be between 10 and 600")
    for name in ("separator", "listener", "writer"):          # loading is timed apart from the work
        model(name)
    first = speedtest(secs)
    again = speedtest(secs) if inp.get("twice", True) else None  # the second run is the steady speed
    gpu = torch.cuda.get_device_name(0) if DEV == "cuda" else "none (CPU)"
    return {"gpu": gpu, "vram_gb": round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1) if DEV == "cuda" else 0,
            "song_secs": secs, "first_run": first, "second_run": again, "model_load_secs": dict(LOAD),
            "install_secs": float(os.environ.get("INSTALL_SECS") or 0), "import_secs": round(T_READY - T_START, 1),
            "torch": torch.__version__, "worker": os.environ.get("RUNPOD_POD_ID", "")}


T_READY = time.time()
if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
