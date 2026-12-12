#!/usr/bin/env python3
# FROZEN COPY. The karaoke system lives in github.com/callis11/barkaoke since Dec 12, 2026: change it THERE.
# This file stays only because a helper PC set up before the move downloads it at every start; started that
# way it fetches the home's copy and runs that instead (new_home() below). See MOVED.md.
"""Fast voice timing: when each word of a song is sung in THIS video, in seconds instead of minutes.

Same job as voicealign.py (same command line, same result file), a different way of doing it:
  1. the music is taken away with a small U-Net (Spleeter's 2-stem model: its published weights, run here in PyTorch,
     no TensorFlow). A few seconds a song, where Demucs needs minutes.
  2. a small model made for SUNG lyrics says which sound is being sung, 29 times a second (Huang, Benetos & Ewert,
     "Improving Lyrics Alignment through Joint Pitch Detection", ICASSP 2022). It was trained on exactly this kind
     of separated singing. A helper model from the same paper says where a new line is likely to start.
  3. the lyrics, turned into their sounds, are laid over that, the one way that fits best from start to finish.
A second model from the same paper does step 2 and 3 again by itself: a line both models put in the same place
(within 0.3 s) is marked "sure". On 20 real songs with hand-made timings (JamendoLyrics, English): 95% of lines
within 0.4 s, 97% within 1 s; sure lines 98% within 0.4 s; about 10 s a song on two processor cores.

    python fastvoice.py <video> <lyrics.json> <out.json> [models folder] [--ffmpeg=...] [--threads=N] [--priority=below]
    (--priority=below: nothing is on the TV, so don't crawl at Windows' idle priority; see unthrottle)
    python fastvoice.py --fetch <models folder>          (only download the models, about 200 MB, one time)
    python fastvoice.py --serve <models folder> [--port=5560] [--karaoke=karaoke]
        HELPER: stays running on a faster computer on the home network (best with an NVIDIA graphics card), keeps
        the models loaded and times the songs the karaoke PC sends it. It tells the karaoke PC it's there; the
        karaoke PC does the job itself whenever no helper answers. Set up by setup-helper.ps1.
    python fastvoice.py --selftest <models folder>       (which processor or graphics card it would use, and how fast)
lyrics.json = ["line", ...] or [[rough seconds or null, "line"], ...]
out.json = {"lines": [{"t", "end", "conf", "sure", "words"}], "how", "heard", "sure", "by": "fast", "secs": {...}}

Needs torch and numpy (already on the PC for voicealign.py), and `pip install cmudict` (how words are said) plus
`pip install --no-deps g2p_en` (only its small spelling-to-sound weights are used, for words not in the dictionary).
The models come from their authors' own GitHub pages the first time (both MIT licensed) and are checked on arrival.
"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time

import numpy as np

SR = 44100                                    # what the separator wants
N_FFT, HOP, BINS, PATCH = 4096, 1024, 1024, 512
STEP = 256 / 22050 * 3                        # seconds between the listening model's answers (about 29 a second)
HEARD = 0.25                                  # a sound counts as heard when the model gives it at least this much
AGREE = 0.3                                   # both models within this many seconds = a sure line
LOOSE = {"leave": 6.0, "other": 0.3}          # viterbi_loose's two costs. Measured Dec 12 on the 20 hand-timed songs with
#   the words "borrowed from another version" (a verse missing, a verse too many, at the start, the middle, the end):
#   lines on time 92-96% (the plain way: 75-83%), 9 in 10 of the lines that aren't sung left out, 1.6% of the sung
#   lines left out. With the RIGHT words it also beats the plain way (96.3% against 94.5%).
BLANK = 40
PHONES = ['AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'B', 'CH', 'D', 'DH', 'EH', 'ER', 'EY', 'F', 'G', 'HH', 'IH', 'IY',
          'JH', 'K', 'L', 'M', 'N', 'NG', 'OW', 'OY', 'P', 'R', 'S', 'SH', 'T', 'TH', 'UH', 'UW', 'V', 'W', 'Y',
          'Z', 'ZH', ' ']
HIDE = 0x08000040 if os.name == "nt" else 0   # no window, idle priority
MAX_SECS = 1200                               # nothing longer than 20 minutes is a song

_MTL = "https://raw.githubusercontent.com/jhuang448/LyricsAlignment-MTL/dde51396875c65fd4fd4cc8f0c523fffec1002be/checkpoints/"
FILES = {                                     # name: (where from, bytes, sha256)
    "2stems.tar.gz": ("https://github.com/deezer/spleeter/releases/download/v1.4.0/2stems.tar.gz", 73109797,
                      "f3a90b39dd2874269e8b05a48a86745df897b848c61f3958efc80a39152bd692"),
    "checkpoint_Baseline": (_MTL + "checkpoint_Baseline", 57289716,
                            "b420ea97032691b3f51e271c0b688a85e168d7b7ee89baf6725f601ccd07bb45"),
    "checkpoint_MTL": (_MTL + "checkpoint_MTL", 68900020,
                       "826559e7e810bf8f90223d8fd5c66525c01ad4dd9cdc19d019f39f784e7ed3c1"),
    "checkpoint_BDR": (_MTL + "checkpoint_BDR", 1858932,
                       "a3955b290311bec16f04253eac328147d444f275f263315490ec5faf1a668fc9"),
}


def ffmpeg_bin():
    for a in sys.argv[1:]:
        if a.startswith("--ffmpeg="):
            return a.split("=", 1)[1]
    return os.environ.get("FFMPEG", "ffmpeg")


def decode(path, rate=SR, channels=2):
    """The video's sound as floats, shape (channels, samples)."""
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-vn", "-t", str(MAX_SECS), "-ac", str(channels),
                          "-ar", str(rate), "-f", "f32le", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                         **({"creationflags": HIDE} if HIDE else {})).stdout
    a = np.frombuffer(raw, dtype=np.float32)
    return a[: len(a) // channels * channels].reshape(-1, channels).T.copy()


def decode_bytes(data, fmt, rate=SR, channels=2):
    """The sound the karaoke PC sent, as floats (channels, samples). fmt "s16" = plain 16-bit samples at 44.1 kHz
    stereo; "file" = the video's own sound track, still packed (a tenth the size), unpacked here with ffmpeg."""
    if fmt == "s16":
        a = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    else:
        raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", "pipe:0", "-vn", "-t", str(MAX_SECS), "-ac", str(channels),
                              "-ar", str(rate), "-f", "f32le", "-"], input=data,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
                             **({"creationflags": 0x08000000} if os.name == "nt" else {})).stdout
        a = np.frombuffer(raw, dtype=np.float32)
    return a[: len(a) // channels * channels].reshape(-1, channels).T.copy()


# ---------- 0. the models: fetched once, checked, kept in one folder ----------
def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(folder):
    """Make sure the four model files are in `folder` (downloads what's missing; each is checked against its known
    size and fingerprint, so a cut-off or changed download is never used). Returns the folder."""
    import urllib.request
    os.makedirs(folder, exist_ok=True)
    for name, (url, size, sha) in FILES.items():
        dst = os.path.join(folder, name)
        if os.path.exists(dst) and os.path.getsize(dst) == size:
            continue
        tmp = dst + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": "bar-karaoke-fastvoice"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            for b in iter(lambda: r.read(1 << 20), b""):
                f.write(b)
        if os.path.getsize(tmp) != size or _sha(tmp) != sha:
            os.remove(tmp)
            raise RuntimeError("download of %s didn't match what was expected" % name)
        os.replace(tmp, dst)
    ck = os.path.join(folder, "2stems")
    want = {"model.index": 5244, "model.data-00000-of-00001": 78614080}
    if not all(os.path.exists(os.path.join(ck, n)) and os.path.getsize(os.path.join(ck, n)) == s for n, s in want.items()):
        import tarfile
        os.makedirs(ck, exist_ok=True)
        with tarfile.open(os.path.join(folder, "2stems.tar.gz")) as tar:
            for m in tar.getmembers():                        # only the two files we know, written under our own names
                n = os.path.basename(m.name)
                if n in want and m.isfile():
                    with tar.extractfile(m) as src, open(os.path.join(ck, n + ".part"), "wb") as out:
                        for b in iter(lambda: src.read(1 << 20), b""):
                            out.write(b)
                    os.replace(os.path.join(ck, n + ".part"), os.path.join(ck, n))
    return folder


# ---------- 0b. reading a TensorFlow checkpoint with plain Python (no TensorFlow) ----------
def _varint(b, i):
    x = s = 0
    while True:
        c = b[i]
        i += 1
        x |= (c & 0x7F) << s
        if c < 0x80:
            return x, i
        s += 7


def _block(buf, off, size):
    if buf[off + size] != 0:                                  # 1 = snappy; TensorFlow writes these uncompressed
        raise ValueError("compressed checkpoint index")
    blk = buf[off:off + size]
    n = struct.unpack("<I", blk[-4:])[0]
    end = len(blk) - 4 - 4 * n
    i, key, out = 0, b"", []
    while i < end:
        shared, i = _varint(blk, i)
        non, i = _varint(blk, i)
        vlen, i = _varint(blk, i)
        key = key[:shared] + blk[i:i + non]
        i += non
        out.append((key, blk[i:i + vlen]))
        i += vlen
    return out


def _fields(b):
    """A protobuf message -> {field number: [values]} (varints as ints, the rest as bytes)."""
    i, out = 0, {}
    while i < len(b):
        tag, i = _varint(b, i)
        f, wt = tag >> 3, tag & 7
        if wt == 0:
            v, i = _varint(b, i)
        elif wt == 1:
            v, i = b[i:i + 8], i + 8
        elif wt == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif wt == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError("unknown protobuf wire type")
        out.setdefault(f, []).append(v)
    return out


def read_checkpoint(prefix):
    """{variable name: float32 array} for the checkpoint at `prefix` (".../model"): the index file is a table of
    {name: where its numbers sit in the data file}."""
    with open(prefix + ".index", "rb") as f:
        idx = f.read()
    if struct.unpack("<Q", idx[-8:])[0] != 0xDB4775248B80FB57:
        raise ValueError("not a TensorFlow checkpoint index")
    foot = idx[-48:]
    _, i = _varint(foot, 0)
    _, i = _varint(foot, i)                                   # the meta-index block: not needed
    ioff, i = _varint(foot, i)
    isize, i = _varint(foot, i)
    where = {}
    for _, handle in _block(idx, ioff, isize):
        off, j = _varint(handle, 0)
        size, j = _varint(handle, j)
        for key, val in _block(idx, off, size):
            if not key:
                continue                                      # the header entry
            e = _fields(val)
            if e.get(1, [0])[0] != 1 or 7 in e:               # float32 only, no sliced variables
                continue
            dims = [_fields(d).get(1, [0])[0] for sh in e.get(2, []) for d in _fields(sh).get(2, [])]
            where[key.decode()] = (e.get(3, [0])[0], e.get(4, [0])[0], e.get(5, [0])[0], dims)
    out = {}
    with open(prefix + ".data-00000-of-00001", "rb") as f:
        for name, (shard, off, size, dims) in where.items():
            if shard != 0:
                raise ValueError("checkpoint in several pieces")
            f.seek(off)
            a = np.frombuffer(f.read(size), dtype="<f4")
            if a.size != (int(np.prod(dims)) if dims else 1):
                raise ValueError("bad size for " + name)
            out[name] = a.reshape(dims).copy()
    return out


# ---------- 1. only the singer: Spleeter's U-Net ----------
def _nets():
    """The model classes (made on first use, so the file can be read and tested without torch)."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            ch = [2, 16, 32, 64, 128, 256, 512]
            self.down = nn.ModuleList(nn.Conv2d(ch[i], ch[i + 1], 5, 2) for i in range(6))
            self.dbn = nn.ModuleList(nn.BatchNorm2d(ch[i + 1], eps=1e-3) for i in range(6))
            ups = [(512, 256), (512, 128), (256, 64), (128, 32), (64, 16), (32, 1)]
            self.up = nn.ModuleList(nn.ConvTranspose2d(a, b, 5, 2) for a, b in ups)
            self.ubn = nn.ModuleList(nn.BatchNorm2d(b, eps=1e-3) for _, b in ups)
            self.last = nn.Conv2d(1, 2, 4, dilation=2, padding=3)

        def forward(self, x):                                 # [pieces, 2, time 512, bins 1024] loudness
            skips, h = [], x
            for conv, bn in zip(self.down, self.dbn):
                c = conv(F.pad(h, (1, 2, 1, 2)))              # TensorFlow's "same" padding for a step of 2
                skips.append(c)
                h = F.leaky_relu(bn(c), 0.2)
            h = skips[5]
            for i, (up, bn) in enumerate(zip(self.up, self.ubn)):
                u = bn(F.relu(up(h)[:, :, 1:-2, 1:-2]))
                h = torch.cat([skips[4 - i], u], 1) if i < 5 else u
            return torch.sigmoid(self.last(h)) * x

    class ResCNN(nn.Module):
        def __init__(self, ch=32, feats=128):
            super().__init__()
            self.cnn1, self.cnn2 = nn.Conv2d(ch, ch, 3, 1, 1), nn.Conv2d(ch, ch, 3, 1, 1)
            self.n1, self.n2 = nn.LayerNorm(feats), nn.LayerNorm(feats)

        def forward(self, x):
            r = x
            x = self.cnn1(F.gelu(self.n1(x.transpose(2, 3)).transpose(2, 3)))
            x = self.cnn2(F.gelu(self.n2(x.transpose(2, 3)).transpose(2, 3)))
            return x + r

    class Acoustic(nn.Module):
        """kind: 41 = the plain model, (41, 47) = the one trained with pitch, 1 = the line-start helper."""
        def __init__(self, kind=41):
            super().__init__()
            self.kind = kind
            dim = 32 if kind == 1 else 256
            self.first = nn.Conv2d(1, 32, 3, 1, 1)
            self.res = ResCNN()
            self.fc = nn.Linear(32 * 64, dim)
            self.l1 = nn.LSTM(dim, dim, batch_first=True, bidirectional=True)
            self.l2 = nn.LSTM(dim * 2, dim, bidirectional=True)    # as published: these two see each moment by itself
            self.l3 = nn.LSTM(dim * 2, dim, bidirectional=True)
            self.out = nn.Linear(dim * 2, kind[0] * kind[1] if isinstance(kind, tuple) else kind)

        def front(self, mel):                                 # [1, 1, 128, T] -> [1, T/3, dim]
            x = F.max_pool2d(self.res(F.relu(self.first(mel))), (2, 3))
            return self.fc(x.flatten(1, 2).transpose(1, 2))

        def back(self, x):                                    # [1, T', dim] -> [T', 41] log-probabilities (or [T'] for the helper)
            x, _ = self.l1(x)
            x, _ = self.l2(x)
            x, _ = self.l3(x)
            x = self.out(x)[0]
            if self.kind == 1:
                return torch.sigmoid(x[:, 0])
            if isinstance(self.kind, tuple):
                x = x.view(-1, *self.kind).sum(2)
            return F.log_softmax(x, 1)

    return UNet, Acoustic


def load_unet(vars_, n):
    """The n-th U-Net in Spleeter's checkpoint (0 = vocals, 1 = everything else)."""
    import torch
    def name(kind, k):
        return kind + ("_%d" % k if k else "")
    net = _nets()[0]()
    sd = {}
    for i in range(6):
        sd[f"down.{i}.weight"] = vars_[name("conv2d", n * 7 + i) + "/kernel"].transpose(3, 2, 0, 1)
        sd[f"down.{i}.bias"] = vars_[name("conv2d", n * 7 + i) + "/bias"]
        for mod, kk in (("dbn", n * 12 + i), ("ubn", n * 12 + 6 + i)):
            b = name("batch_normalization", kk)
            sd[f"{mod}.{i}.weight"], sd[f"{mod}.{i}.bias"] = vars_[b + "/gamma"], vars_[b + "/beta"]
            sd[f"{mod}.{i}.running_mean"], sd[f"{mod}.{i}.running_var"] = vars_[b + "/moving_mean"], vars_[b + "/moving_variance"]
        t = name("conv2d_transpose", n * 6 + i)
        sd[f"up.{i}.weight"] = vars_[t + "/kernel"].transpose(3, 2, 0, 1)
        sd[f"up.{i}.bias"] = vars_[t + "/bias"]
    sd["last.weight"] = vars_[name("conv2d", n * 7 + 6) + "/kernel"].transpose(3, 2, 0, 1)
    sd["last.bias"] = vars_[name("conv2d", n * 7 + 6) + "/bias"]
    missing = net.load_state_dict({k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in sd.items()}, strict=False)
    if [k for k in missing.missing_keys if "num_batches_tracked" not in k] or missing.unexpected_keys:
        raise ValueError("the separator's weights don't fit")
    return net.eval()


def separate(wav, nets, batch=4, device="cpu"):
    """wav [2, samples] at 44.1 kHz -> the singer alone, mono at 22.05 kHz (a tensor on `device`). Each net says how
    loud its part (voice, everything else) is in every corner of the sound picture; the voice keeps its share of the
    mix (Spleeter's way)."""
    import torch
    import torch.nn.functional as F
    X = torch.stft(torch.from_numpy(wav).to(device), N_FFT, HOP, window=torch.hann_window(N_FFT, device=device),
                   return_complex=True)[:, :BINS]
    T = X.shape[-1]
    mag = F.pad(X.abs().permute(0, 2, 1), (0, 0, 0, (-T) % PATCH))        # [2, T padded, 1024]
    patches = mag.reshape(2, -1, PATCH, BINS).permute(1, 0, 2, 3)         # [pieces, 2, 512, 1024]
    outs = [[] for _ in nets]
    with torch.no_grad():
        for a in range(0, patches.shape[0], batch):
            for k, net in enumerate(nets):
                outs[k].append(net(patches[a:a + batch]))
    v2, a2 = (torch.cat(o).permute(1, 0, 2, 3).reshape(2, -1, BINS)[:, :T] ** 2 for o in outs)
    mask = (v2 + 5e-11) / (v2 + a2 + 1e-10)
    V = (X * mask.permute(0, 2, 1)).mean(0)                   # mono, [1024, T]
    V = torch.cat([V, torch.zeros(1, T, dtype=V.dtype, device=device)])   # 1025 bins = a 2048-point transform at half the rate
    return torch.istft(V, N_FFT // 2, HOP // 2, window=torch.hann_window(N_FFT // 2, device=device),
                       length=wav.shape[1] // 2) * 0.5


# ---------- 2. which sound is sung when ----------
def load_acoustic(path, kind=41):
    import torch
    sd = torch.load(path, map_location="cpu", weights_only=True)["model_state_dict"]
    ren = {"cnn_layers.0.": "first.", "rescnn_layers.0.cnn1.": "res.cnn1.", "rescnn_layers.0.cnn2.": "res.cnn2.",
           "rescnn_layers.0.layer_norm1.layer_norm.": "res.n1.", "rescnn_layers.0.layer_norm2.layer_norm.": "res.n2.",
           "fully_connected.": "fc.", "classifier.0.": "out."}
    for i in range(3):
        ren[f"bilstm.{i}.BiLSTM."] = ren[f"bilstm_layers.{i}.BiLSTM."] = f"l{i + 1}."
    new = {}
    for k, v in sd.items():
        k = k[7:] if k.startswith("module.") else k
        for a, b in ren.items():
            if k.startswith(a):
                new[b + k[len(a):]] = v
                break
        else:
            raise KeyError(k)
    net = _nets()[1](kind)
    net.load_state_dict(new)
    return net.eval()


def mel_bank(sr=22050, n_fft=512, n_mels=128):
    """The mel filters the models were trained with (torchaudio's defaults: HTK scale, not normalised): [257, 128]."""
    import torch
    freqs = torch.linspace(0, sr // 2, n_fft // 2 + 1)
    m = torch.linspace(0.0, 2595.0 * float(np.log10(1.0 + (sr / 2) / 700.0)), n_mels + 2)
    f = 700.0 * (10.0 ** (m / 2595.0) - 1.0)
    d = f[1:] - f[:-1]
    sl = f[None, :] - freqs[:, None]
    return torch.clamp(torch.minimum(-sl[:, :-2] / d[:-1], sl[:, 2:] / d[1:]), min=0.0)


def listen(voice, nets, piece=2580, edge=12):
    """voice (mono, 22.05 kHz, a tensor) -> each model's answers [about 29 a second] as numpy. The first layers only
    look a few frames to each side, so they run in pieces (a long song then doesn't need gigabytes); the layer that
    reads along the whole song runs once over all of it. piece and edge are multiples of 3 (the models answer every
    third frame)."""
    import torch
    S = torch.stft(voice, 512, 256, window=torch.hann_window(512, device=voice.device), return_complex=True).abs() ** 2
    mel = (S.T @ mel_bank().to(voice.device)).T               # [128, T]
    T = mel.shape[1]
    n = int(len(voice) / 22050 // STEP)
    out = []
    with torch.no_grad():
        for net in nets:
            feats = []
            for a in range(0, T, piece):
                lo, hi = max(0, a - edge), min(T, a + piece + edge)
                f = net.front(mel[None, None, :, lo:hi])[0]
                f0 = (a - lo) // 3
                feats.append(f[f0:f0 + (min(T, a + piece) - a) // 3])
            out.append(net.back(torch.cat(feats)[None]).float().cpu().numpy()[:n])
    return out


# ---------- 3. words -> sounds ----------
class Sounds:
    """How each word is said, as the 39 sounds the model knows: the CMU pronouncing dictionary for known words, and
    for the rest (names, slang, made-up words) the small spelling-to-sound network that ships inside g2p_en."""
    P = ["<pad>", "<unk>", "<s>", "</s>"] + [
        'AA0', 'AA1', 'AA2', 'AE0', 'AE1', 'AE2', 'AH0', 'AH1', 'AH2', 'AO0', 'AO1', 'AO2', 'AW0', 'AW1', 'AW2', 'AY0', 'AY1',
        'AY2', 'B', 'CH', 'D', 'DH', 'EH0', 'EH1', 'EH2', 'ER0', 'ER1', 'ER2', 'EY0', 'EY1', 'EY2', 'F', 'G', 'HH', 'IH0', 'IH1',
        'IH2', 'IY0', 'IY1', 'IY2', 'JH', 'K', 'L', 'M', 'N', 'NG', 'OW0', 'OW1', 'OW2', 'OY0', 'OY1', 'OY2', 'P', 'R', 'S', 'SH',
        'T', 'TH', 'UH0', 'UH1', 'UH2', 'UW', 'UW0', 'UW1', 'UW2', 'V', 'W', 'Y', 'Z', 'ZH']
    G = ["<pad>", "<unk>", "</s>"] + list("abcdefghijklmnopqrstuvwxyz")
    PLAIN = {"a": "AE", "b": "B", "c": "K", "d": "D", "e": "EH", "f": "F", "g": "G", "h": "HH", "i": "IH", "j": "JH", "k": "K",
             "l": "L", "m": "M", "n": "N", "o": "OW", "p": "P", "q": "K", "r": "R", "s": "S", "t": "T", "u": "AH", "v": "V",
             "w": "W", "x": "S", "y": "Y", "z": "Z"}

    def __init__(self):
        import importlib.util
        import cmudict
        self.cmu = cmudict.dict()
        self.v = None
        spec = importlib.util.find_spec("g2p_en")             # only its weights file is used (importing it needs nltk data)
        if spec and spec.submodule_search_locations:
            f = os.path.join(list(spec.submodule_search_locations)[0], "checkpoint20.npz")
            if os.path.exists(f):
                self.v = dict(np.load(f))
        self.memo = {}

    @staticmethod
    def _cell(x, h, w_ih, w_hh, b_ih, b_hh):
        a, b = x @ w_ih.T + b_ih, h @ w_hh.T + b_hh
        k = a.shape[-1] * 2 // 3
        rz = 1 / (1 + np.exp(-(a[:, :k] + b[:, :k])))
        r, z = np.split(rz, 2, -1)
        return (1 - z) * np.tanh(a[:, k:] + r * b[:, k:]) + z * h

    def guess(self, word):
        """A word the dictionary doesn't have, sounded out from its spelling."""
        v = self.v
        if v is None:
            return [self.PLAIN[ch] for ch in word if ch in self.PLAIN]
        h = np.zeros((1, v["enc_w_hh"].shape[-1]), np.float32)
        for ch in list(word) + ["</s>"]:
            x = v["enc_emb"][[self.G.index(ch) if ch in self.G else 1]]
            h = self._cell(x, h, v["enc_w_ih"], v["enc_w_hh"], v["enc_b_ih"], v["enc_b_hh"])
        dec, out = v["dec_emb"][[2]], []
        for _ in range(20):
            h = self._cell(dec, h, v["dec_w_ih"], v["dec_w_hh"], v["dec_b_ih"], v["dec_b_hh"])
            p = int((h @ v["fc_w"].T + v["fc_b"]).argmax())
            if p == 3:
                break
            out.append(self.P[p])
            dec = v["dec_emb"][[p]]
        return out

    def word(self, w):
        """One word (lower case, letters and apostrophes) -> its sounds, stress marks dropped."""
        if w not in self.memo:
            p = (self.cmu.get(w) or [None])[0]
            if p is None:
                bare = w.strip("'")
                if w.endswith("in'") and self.cmu.get(bare + "g"):                    # lovin' -> loving, with an n at the end
                    p = self.cmu[bare + "g"][0][:-1] + ["N"]
                if p is None:
                    p = (self.cmu.get(bare) or [None])[0]
                if p is None:
                    p = self.guess(re.sub(r"[^a-z]", "", w))
            self.memo[w] = [x.rstrip("012") for x in p if x.rstrip("012") in PHONES[:-1]]
        return self.memo[w]


_SOUNDS = []


def tokens_for(lines):
    """The lyrics as the model's sounds: ([class per sound], [(line no., word no.) per sound]). Words are joined by
    the model's word-gap class. Anything that isn't a word (numbers, symbols) is left out."""
    if not _SOUNDS:
        _SOUNDS.append(Sounds())
    idx = {p: i for i, p in enumerate(PHONES)}
    toks, owner = [], []
    for li, line in enumerate(lines):
        words = re.sub(r"[^a-z' ]+", " ", str(line).lower().replace("’", "'")).split()
        for wi, w in enumerate(words):
            ids = [idx[p] for p in _SOUNDS[0].word(w)]
            if not ids:
                continue
            if toks:
                toks.append(idx[' '])
                owner.append((-1, -1))
            toks += ids
            owner += [(li, wi)] * len(ids)
    return toks, owner


# ---------- 4. lay the lyrics over it (plain numpy) ----------
def viterbi(E, toks, blank, window=None, extra=None):
    """The best way to spend the frames on the sounds, in order (CTC forced alignment): for each sound, the frames it
    sits on -> [(first frame, last frame, mean probability)]. None if the lyrics can't fit.
    window = [(first frame, last frame) per sound]: where each sound is allowed to be.
    extra = ([True for a sound that starts a line], [a bonus per frame]): added while the path sits on those sounds
    (the line-start helper's say)."""
    T, S = E.shape[0], len(toks)
    if S == 0 or T < S:
        return None
    y = np.asarray(toks)
    st = np.full(2 * S + 1, blank)
    st[1::2] = y                                              # blank, y1, blank, y2, ... blank
    skip = np.zeros(2 * S + 1, dtype=bool)                    # may jump over the blank between two different sounds
    skip[3::2] = y[1:] != y[:-1]
    NEG = np.float32(-1e30)
    cur = np.full(2 * S + 1, NEG, dtype=np.float32)
    cur[0], cur[1] = E[0, blank], E[0, st[1]]
    back = np.zeros((T, 2 * S + 1), dtype=np.uint8)
    xm = xv = None
    if extra is not None:
        xm = np.zeros(2 * S + 1, dtype=np.float32)
        xm[1::2] = np.asarray(extra[0], dtype=np.float32)
        xv = np.asarray(extra[1], dtype=np.float32)
        cur[1] += xm[1] * xv[0]
    lo = hi = None
    if window is not None:
        w = np.asarray(window, dtype=np.int64)
        lo, hi = np.zeros(2 * S + 1, dtype=np.int64), np.full(2 * S + 1, T, dtype=np.int64)
        lo[1::2], hi[1::2] = w[:, 0], w[:, 1]
        lo[2::2], hi[0:-1:2] = w[:, 0], w[:, 1]                # a gap may sit anywhere between its two sounds' limits
        cur[lo > 0] = NEG
    for t in range(1, T):
        a = cur
        b = np.concatenate(([NEG], cur[:-1]))
        c = np.where(skip, np.concatenate(([NEG, NEG], cur[:-2])), NEG)
        best = np.maximum(np.maximum(a, b), c)
        back[t] = np.where(best == a, 0, np.where(best == b, 1, 2))
        cur = best + E[t, st]
        if xm is not None:
            cur += xm * xv[t]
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
    for t in np.nonzero(path % 2 == 1)[0]:
        k = path[t] // 2
        if spans[k] is None:
            spans[k] = [t, t, P[t], 1]
        else:
            spans[k][1] = t
            spans[k][2] += P[t]
            spans[k][3] += 1
    return [(sp[0], sp[1], sp[2] / sp[3]) if sp else None for sp in spans]


def viterbi_loose(E, toks, owner, blank, extra=None, leave=3.0, other=1.0):
    """viterbi() for words that come from ANOTHER VERSION of the song (another upload, the lyrics site's record of the
    album cut): the text may have lines this video never sings, and the video may sing lines the text doesn't have.
    - A whole line may be LEFT OUT, at a cost of `leave` per sound in it (about what a sound costs when it is forced
      onto singing that isn't it). Its sounds come back as None.
    - Between two lines the path may sit on singing it has no words for (`other`: the cost per frame of doing so,
      on top of how sure the model is that something is being sung there), instead of having to call it silence.
    No rough timing here: there is none to trust. Returns the same spans as viterbi(), or None."""
    T, S = E.shape[0], len(toks)
    if S == 0 or T < 4:
        return None
    y = np.asarray(toks)
    st = np.full(2 * S + 1, blank)
    st[1::2] = y
    skip = np.zeros(2 * S + 1, dtype=bool)
    skip[3::2] = y[1:] != y[:-1]
    first, count = [], []                                     # per line that has sounds: its first sound, how many sounds
    seen = {}
    for k, (li, _) in enumerate(owner):
        if li < 0:
            continue
        if li not in seen:
            seen[li] = len(first)
            first.append(k)
            count.append(0)
        count[seen[li]] += 1
    L = len(first)
    B = np.asarray([2 * k for k in first], dtype=np.int64)    # the gap state just before each line's first sound
    B[0] = 0
    P = np.concatenate(([0.0], np.cumsum(np.asarray(count, dtype=np.float64) * leave))).astype(np.float32)   # cost of leaving out lines 0..j-1
    NEG = np.float32(-1e30)
    Eb = E[:, blank]
    star = np.log(np.maximum(1.0 - np.exp(Eb.astype(np.float64)), 1e-9)).astype(np.float32) - np.float32(other)
    wait = np.maximum(Eb, star)                               # between lines: silence, or singing there are no words for
    gaps = np.zeros(2 * S + 1, dtype=bool)
    gaps[B] = True
    gaps[2 * S] = True
    cur = np.full(2 * S + 1, NEG, dtype=np.float32)
    cur[0], cur[1] = wait[0], E[0, st[1]]
    back = np.zeros((T, 2 * S + 1), dtype=np.uint8)
    jump = np.full((T, L), -1, dtype=np.int32)
    xm = xv = None
    if extra is not None:
        xm = np.zeros(2 * S + 1, dtype=np.float32)
        xm[1::2] = np.asarray(extra[0], dtype=np.float32)
        xv = np.asarray(extra[1], dtype=np.float32)
        cur[1] += xm[1] * xv[0]
    ar = np.arange(L)
    for t in range(1, T):
        a = cur
        b = np.concatenate(([NEG], cur[:-1]))
        c = np.where(skip, np.concatenate(([NEG, NEG], cur[:-2])), NEG)
        best = np.maximum(np.maximum(a, b), c)
        back[t] = np.where(best == a, 0, np.where(best == b, 1, 2))
        if L > 1:                                             # from the gap before line m straight to the gap before line j
            A = cur[B] + P[:L]
            pm = np.maximum.accumulate(A)
            who = np.maximum.accumulate(np.where(A >= pm, ar, 0))
            cand = pm[:-1] - P[1:L]
            better = cand > best[B[1:]]
            if better.any():
                jj = np.nonzero(better)[0] + 1
                best[B[jj]] = cand[jj - 1]
                jump[t, jj] = who[jj - 1]
        em = E[t, st]
        em = np.where(gaps, wait[t], em)
        cur = best + em
        if xm is not None:
            cur += xm * xv[t]
    ends = [(cur[2 * S], 2 * S, -1), (cur[2 * S - 1], 2 * S - 1, -1)]
    tail = cur[B] - (P[L] - P[:L])                            # stop before line m: the lines from m on are left out
    m = int(np.argmax(tail))
    ends.append((tail[m], int(B[m]), m))
    score, s, _ = max(ends, key=lambda x: x[0])
    if score <= NEG / 2:
        return None
    line_of = {int(B[j]): j for j in range(L)}
    path = np.empty(T, dtype=np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = s
        j = line_of.get(s)
        if j is not None and jump[t, j] >= 0:
            s = int(B[jump[t, j]])
        else:
            s -= int(back[t, s])
    spans = [None] * S
    Pr = np.exp(E[np.arange(T), st[path]])
    for t in np.nonzero(path % 2 == 1)[0]:
        k = path[t] // 2
        if spans[k] is None:
            spans[k] = [t, t, Pr[t], 1]
        else:
            spans[k][1] = t
            spans[k][2] += Pr[t]
            spans[k][3] += 1
    return [(sp[0], sp[1], sp[2] / sp[3]) if sp else None for sp in spans]


def lines_from(spans, owner, lines, frame=STEP):
    """Per lyric line: {"t": start, "end": end, "conf": 0..1 how sure, "words": [[start, end], ...]} (seconds).
    A line with nothing to say (no words the model can spell) has t = None."""
    out = [{"t": None, "end": None, "conf": 0.0, "words": [], "_p": []} for _ in lines]
    for sp, (li, wi) in zip(spans, owner):
        if li < 0 or sp is None:
            continue
        o = out[li]
        a, b = round(sp[0] * frame, 2), round((sp[1] + 1) * frame, 2)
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
        o["conf"] = round(float(np.mean(np.asarray(p) >= HEARD)), 3) if p else 0.0   # the share of its sounds that were heard
        for k in ("t", "end"):
            o[k] = None if o[k] is None else float(o[k])
        o["words"] = [[float(a), float(b)] for a, b in (w for w in o["words"] if w)]
    return out


def heard(res):
    """How much of the song was heard: the middle line's share of sounds heard."""
    c = sorted(r["conf"] for r in res if r["t"] is not None)
    return c[len(c) // 2] if c else 0.0


def windows(owner, rough, T, slack):
    """Where each sound may sit when a rough timing is known: within `slack` seconds of its line's rough time."""
    known = [(i, r) for i, r in enumerate(rough) if r is not None]
    def near(li):
        return min(known, key=lambda x: abs(x[0] - li))[1] if li >= len(rough) or rough[li] is None else rough[li]
    win = []
    for li, _ in owner:
        if li < 0:
            win.append(win[-1] if win else (0, T))
            continue
        win.append((max(0, int((near(li) - slack) / STEP)), min(T, int((near(li) + slack + 12) / STEP))))
    return win


def align_lyrics(E, E2, starts, lines, rough=None, slack=20.0, weight=0.8, loose=False):
    """E = the main model's answers, E2 = the second model's, starts = the helper's line-start probability.
    Two tries with the main model, the better-heard one wins: no hints, and (when a rough timing is known) each line
    kept within `slack` seconds of it. The second model then does the winning try by itself; a line both put within
    0.3 s of each other is sure. Returns (lines, "free"/"near", the losing try for the scorecard).
    loose=True: the words are from another version of the song (viterbi_loose): no rough timing is used, a line
    that isn't sung here comes back with t None and "out": True. Returns (lines, "loose", {})."""
    toks, owner = tokens_for(lines)
    T = min(E.shape[0], E2.shape[0], len(starts))
    E, E2 = E[:T], E2[:T]
    first, seen = [], set()
    for li, _ in owner:
        first.append(li >= 0 and li not in seen)
        seen.add(li)
    extra = (first, np.log(np.maximum(starts[:T], 1e-6)) * weight)
    if loose:
        sp = viterbi_loose(E, toks, owner, BLANK, extra, LOOSE["leave"], LOOSE["other"])
        if sp is None:
            return None, None, {}
        res = lines_from(sp, owner, lines)
        sp2 = viterbi_loose(E2, toks, owner, BLANK, extra, LOOSE["leave"], LOOSE["other"])
        other = lines_from(sp2, owner, lines) if sp2 is not None else None
        said = {li for li, _ in owner if li >= 0}
        for i, r in enumerate(res):
            o = other[i]["t"] if other else None
            r["sure"] = bool(r["t"] is not None and o is not None and abs(r["t"] - o) <= AGREE)
            if r["t"] is None and i in said:
                r["out"] = True                               # it has words, and this video doesn't sing them
        return res, "loose", {}
    tries = []
    sp = viterbi(E, toks, BLANK, None, extra)
    if sp is not None:
        tries.append((lines_from(sp, owner, lines), "free", None))
    if rough and any(r is not None for r in rough):
        win = windows(owner, rough, T, slack)
        sp = viterbi(E, toks, BLANK, win, extra)
        if sp is not None:
            tries.append((lines_from(sp, owner, lines), "near", win))
    if not tries:
        return None, None, {}
    res, how, win = max(tries, key=lambda x: heard(x[0]))
    alt = {}
    for r2, h2, _ in tries:
        if h2 != how:
            alt = {"how": h2, "heard": heard(r2), "t": [r["t"] for r in r2]}
    sp2 = viterbi(E2, toks, BLANK, win, extra)
    other = lines_from(sp2, owner, lines) if sp2 is not None else None
    for i, r in enumerate(res):
        o = other[i]["t"] if other else None
        r["sure"] = bool(r["t"] is not None and o is not None and abs(r["t"] - o) <= AGREE)
    return res, how, alt


def sure_share(res):
    have = [r for r in res if r["t"] is not None]
    return round(sum(1 for r in have if r.get("sure")) / len(have), 3) if have else 0.0


class Engine:
    """The five models, loaded once on one device ("cpu", or "cuda" on a computer with an NVIDIA card)."""
    def __init__(self, models, device="cpu"):
        t0 = time.time()
        folder = fetch(models)
        v = read_checkpoint(os.path.join(folder, "2stems", "model"))
        self.device = device
        self.seps = [load_unet(v, 0).to(device), load_unet(v, 1).to(device)]
        self.main = load_acoustic(os.path.join(folder, "checkpoint_Baseline"), 41).to(device)
        self.second = load_acoustic(os.path.join(folder, "checkpoint_MTL"), (41, 47)).to(device)
        self.helper = load_acoustic(os.path.join(folder, "checkpoint_BDR"), 1).to(device)
        for net in (self.main, self.second, self.helper):     # tidy for a graphics card after the move (nothing on a processor)
            for rnn in (net.l1, net.l2, net.l3):
                rnn.flatten_parameters()
        self.load_secs = round(time.time() - t0, 1)

    def run(self, wav, lines, rough=None, loose=False):
        """wav = [2, samples] floats at 44.1 kHz -> the result (see align_song), with the seconds each step took."""
        import torch
        if wav.shape[1] < SR * 20:
            return {"error": "no sound to speak of in this video"}
        t2 = time.time()
        voice = separate(wav, self.seps, batch=4 if self.device == "cpu" else 8, device=self.device)
        if self.device != "cpu":
            torch.cuda.synchronize()
        t3 = time.time()
        E, E2, starts = listen(voice, [self.main, self.second, self.helper])
        del voice
        t4 = time.time()
        res, how, alt = align_lyrics(E, E2, starts, lines, rough, loose=loose)
        if res is None:
            return {"error": "the lyrics don't fit this video's length"}
        return {"lines": res, "how": how, "heard": heard(res), "sure": sure_share(res), "by": "fast", "frames": int(E.shape[0]),
                "step": STEP, "alt": alt, "left_out": sum(1 for r in res if r.get("out")),
                "secs": {"separate": round(t3 - t2, 1), "listen": round(t4 - t3, 1), "align": round(time.time() - t4, 1)}}


def align_song(path, lines, rough=None, threads=None, models=".", loose=False):
    """{"lines": [{"t", "end", "conf", "sure", "words"}], "how": "free"/"near"/"loose", "heard": 0..1, "sure": 0..1
    (the share of the placed lines both models agree on), "left_out": lines not sung here (loose only), "by": "fast",
    "secs": {...}, "frames": n}"""
    ta = time.time()
    import torch
    torch.set_num_threads(max(1, threads or (os.cpu_count() or 4) - 1))
    torch.set_flush_denormal(True)
    t0 = time.time()
    eng = Engine(models)
    t1 = time.time()
    wav = decode(path)
    t2 = time.time()
    res = eng.run(wav, lines, rough, loose)
    if not res.get("error"):
        res["secs"] = dict({"torch": round(t0 - ta, 1), "load": round(t1 - t0, 1), "decode": round(t2 - t1, 1)}, **res["secs"])
    return res


# ---------- 5. the helper: a faster computer on the home network that keeps the models loaded ----------
def pick_device():
    """("cuda", "the card's name") when an NVIDIA card is there AND really works with this PyTorch, else ("cpu", why)."""
    import torch
    try:
        if not torch.cuda.is_available():
            return "cpu", "no NVIDIA graphics card that this PyTorch can use"
        name = torch.cuda.get_device_name(0)
        x = torch.randn(1, 2, 64, 64, device="cuda")
        y = torch.nn.functional.conv2d(x, torch.randn(4, 2, 3, 3, device="cuda"))          # a real sum on the card
        torch.stft(torch.randn(8192, device="cuda"), 512, 256, window=torch.hann_window(512, device="cuda"), return_complex=True)
        float(y.sum().cpu())
        return "cuda", name
    except Exception as e:
        return "cpu", f"graphics card not usable: {type(e).__name__}: {e}"[:160]


class Helper:
    """Keeps an Engine loaded and does one song at a time. The models are let go after a while with no songs (a
    graphics card's memory goes back to whatever else wants it) and loaded again when the next song comes."""
    def __init__(self, models, idle_secs=900):
        import threading
        self.models, self.idle_secs = models, idle_secs
        self.lock = threading.Lock()
        self.eng, self.last, self.jobs, self.busy = None, 0.0, 0, False
        self.device, self.what = pick_device()

    def engine(self):
        if self.eng is None:
            try:
                self.eng = Engine(self.models, self.device)
            except Exception as e:
                if self.device == "cpu":
                    raise
                self.what = f"graphics card gave up loading the models ({type(e).__name__}), using the processor"
                self.device = "cpu"
                self.eng = Engine(self.models, "cpu")
        return self.eng

    def align(self, wav, lines, rough, loose=False):
        import torch
        with self.lock:
            self.busy = True
            try:
                t0 = time.time()
                eng = self.engine()
                load = round(time.time() - t0, 1)
                try:
                    res = eng.run(wav, lines, rough, loose)
                except Exception as e:                        # the card ran out of memory or its driver hiccuped:
                    if self.device == "cpu":                  # once more on the processor, and stay there
                        raise
                    self.what = f"graphics card failed on a song ({type(e).__name__}: {e})"[:160] + ", using the processor"
                    self.eng, self.device = None, "cpu"
                    try:
                        torch.cuda.empty_cache()
                    except Exception:
                        pass
                    res = self.engine().run(wav, lines, rough, loose)
                if not res.get("error"):
                    res["secs"]["load"] = load
                self.jobs += 1
                return res
            finally:
                self.busy = False
                self.last = time.time()

    def tidy(self):
        """Let the models go when no song has come for a while."""
        if self.eng is not None and not self.busy and time.time() - self.last > self.idle_secs and self.lock.acquire(False):
            try:
                self.eng = None
                if self.device != "cpu":
                    import torch
                    torch.cuda.empty_cache()
            finally:
                self.lock.release()


def local_only(addr):
    """True for an address on the home network (or this computer): the helper answers nobody else."""
    import ipaddress
    try:
        ip = ipaddress.ip_address(addr.split("%")[0])
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False


def serve(models, port=5560, karaoke=("karaoke", "karaoke.local"), version_url=None):
    """The helper's little web server: GET /ping (who am I, am I busy), POST /align (the song's sound and lyrics in,
    the timing out). Every half minute it tells the karaoke PC's word finder where it is."""
    import socket
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import torch
    torch.set_flush_denormal(True)
    H = Helper(models)
    started = time.time()
    me = socket.gethostname()

    def about():
        return {"ok": True, "helper": HELPER_V, "name": me, "device": H.device, "what": H.what, "busy": H.busy,
                "jobs": H.jobs, "loaded": H.eng is not None, "up": round(time.time() - started),
                "ffmpeg": bool(_have_ffmpeg())}

    class Web(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def send(self, code, body):
            b = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if not local_only(self.client_address[0]):
                return self.send(403, {"error": "home network only"})
            self.send(200, about())

        def do_POST(self):
            if not local_only(self.client_address[0]):
                return self.send(403, {"error": "home network only"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not self.path.startswith("/align") or n <= 0 or n > 400_000_000:
                    return self.send(400, {"error": "bad request"})
                body = self.rfile.read(n)
                cut = body.index(b"\n")                       # first line: what the song is; the rest: its sound
                head = json.loads(body[:cut].decode("utf-8"))
                t0 = time.time()
                wav = decode_bytes(body[cut + 1:], head.get("fmt", "s16"))
                del body
                t1 = time.time()
                lines = head["lines"]
                rough = None
                if lines and isinstance(lines[0], list):
                    rough, lines = [x[0] for x in lines], [x[1] for x in lines]
                res = H.align(wav, lines, rough, bool(head.get("loose")))
                if not res.get("error"):
                    res["secs"]["decode"] = round(t1 - t0, 1)
                res["mode"] = {"pri": "helper", "host": me, "device": H.device, "what": H.what}
                print(time.strftime("%H:%M:%S"), head.get("name", "a song"), "->", res.get("error") or res.get("secs"), flush=True)
                self.send(200, res)
            except Exception as e:
                print(time.strftime("%H:%M:%S"), "failed:", f"{type(e).__name__}: {e}"[:200], flush=True)
                self.send(500, {"error": f"{type(e).__name__}: {e}"[:300]})

    def announce():                                           # "I'm here" to the karaoke PC, and housekeeping
        seen_version = None
        while True:
            for host in karaoke:
                try:
                    q = f"http://{host}:5556/helper?port={port}&name={me}&device={H.device}"
                    with urllib.request.urlopen(q, timeout=4) as r:
                        r.read()
                    break
                except Exception:
                    continue
            H.tidy()
            if version_url and not H.busy:                    # the karaoke PC got an update: fetch mine and start again
                try:
                    with urllib.request.urlopen(version_url + "?t=%d" % time.time(), timeout=8) as r:
                        v = r.read().decode().strip()
                    if seen_version is None:
                        seen_version = v
                    elif v != seen_version:
                        print(time.strftime("%H:%M:%S"), "new version", v, "- restarting to pick it up", flush=True)
                        os._exit(3)                           # the scheduled task starts it again with the new file
                except Exception:
                    pass
            time.sleep(30)

    print(time.strftime("%H:%M:%S"), f"karaoke helper on port {port}: {H.device} ({H.what})", flush=True)
    threading.Thread(target=announce, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", port), Web).serve_forever()


HELPER_V = 1


def _have_ffmpeg():
    import shutil
    f = ffmpeg_bin()
    return f if (os.path.isabs(f) and os.path.exists(f)) or shutil.which(f) else ""


def selftest(models):
    """Which device would do the work, and how long a made-up 60-second song takes on it."""
    import torch
    torch.set_flush_denormal(True)
    device, what = pick_device()
    t0 = time.time()
    eng = Engine(models, device)
    rng = np.random.default_rng(0)
    wav = (rng.standard_normal((2, SR * 60)) * 0.05).astype(np.float32)
    lines = ["hello hello is anybody there", "sing it again for me now", "one more time around the sun"] * 4
    eng.run(wav, lines)                                       # the first run on a graphics card warms it up
    t1 = time.time()
    res = eng.run(wav, lines)
    return {"device": device, "what": what, "load": round(t1 - t0, 1), "minute_of_song": round(time.time() - t1, 1),
            "secs": res.get("secs"), "error": res.get("error"), "torch": torch.__version__}


def unthrottle(level):
    """Windows: how hard this program is allowed to work. "idle" = the lowest priority there is (a song is on the TV:
    never get in its way). "below" = nothing is on the TV, so work properly: below-normal priority (still behind
    anything a person is doing), and undo what a background task hands down to the programs it starts: slow-lane
    disk reads, memory that's taken back first, and Windows 11's power saving for background work (a slower clock).
    Returns what took, e.g. {"cpu": True, "mem": True, "io": True, "qos": True}; {} anywhere but Windows."""
    if os.name != "nt":
        return {}
    out = {}
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.SetPriorityClass.restype = wintypes.BOOL
        h = k32.GetCurrentProcess()
        out["cpu"] = bool(k32.SetPriorityClass(h, 0x4000 if level == "below" else 0x40))
        if level != "below":
            return out
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.SetProcessInformation.restype = wintypes.BOOL
        mem = wintypes.ULONG(5)                               # ProcessMemoryPriority (0) = MEMORY_PRIORITY_NORMAL (5)
        out["mem"] = bool(k32.SetProcessInformation(h, 0, ctypes.byref(mem), ctypes.sizeof(mem)))

        class Throttle(ctypes.Structure):                     # PROCESS_POWER_THROTTLING_STATE
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
        st = Throttle(1, 1, 0)                                # ProcessPowerThrottling (4): execution-speed throttling off
        out["qos"] = bool(k32.SetProcessInformation(h, 4, ctypes.byref(st), ctypes.sizeof(st)))
        nt = ctypes.WinDLL("ntdll")
        nt.NtSetInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG]
        nt.NtSetInformationProcess.restype = ctypes.c_long
        io = wintypes.ULONG(2)                                # ProcessIoPriority (33) = IoPriorityNormal (2)
        out["io"] = nt.NtSetInformationProcess(h, 33, ctypes.byref(io), ctypes.sizeof(io)) == 0
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:120]
    return out


OLD_HOME = "callis11/bar-ticker/main/karaoke-pc"
NEW_HOME = "callis11/barkaoke/main/karaoke-pc"


def new_home(argv):
    """A helper set up before Dec 12, 2026 (the gaming PC) starts the copy of this program that sits in the
    bar-ticker repository, and watches the version number there. The karaoke system now lives in
    github.com/callis11/barkaoke. Started that old way, this fetches the home's copy and runs it in its place, with
    the version address pointed at the home: the helper follows the move without anyone visiting that computer.
    Anything wrong (no internet, a short or broken file, the home's copy failing): this copy carries on, as before.
    True when the home's copy ran."""
    if "--serve" not in argv or not any(a.startswith("--version=") and OLD_HOME in a for a in argv):
        return False
    import urllib.request
    raw = os.environ.get("KARAOKE_RAW", "https://raw.githubusercontent.com/")      # (a test points this elsewhere)
    live = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fastvoice-home.py")
    try:
        with urllib.request.urlopen(raw + NEW_HOME + "/fastvoice.py?t=%d" % time.time(), timeout=20) as r:
            src = r.read()
        if len(src) < 20000:
            raise ValueError("only %d bytes" % len(src))
        compile(src, live, "exec")
        with open(live + ".new", "wb") as f:
            f.write(src)
        os.replace(live + ".new", live)
    except Exception as e:
        print(time.strftime("%H:%M:%S"), "the home's copy wasn't fetched (%s: %s): running this one" % (type(e).__name__, str(e)[:120]), flush=True)
        return False
    print(time.strftime("%H:%M:%S"), "moved: running the copy from github.com/callis11/barkaoke", flush=True)
    sys.argv = [live] + [a.replace(OLD_HOME, NEW_HOME) for a in argv[1:]]
    import runpy
    try:
        runpy.run_path(live, run_name="__main__")
    except Exception as e:
        print(time.strftime("%H:%M:%S"), "the home's copy stopped (%s: %s): running this one" % (type(e).__name__, str(e)[:160]), flush=True)
        sys.argv = argv
        return False
    return True


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--fetch" in sys.argv[1:]:                             # fastvoice.py --fetch <models folder>
        try:
            fetch(os.path.join(args[0], "fast"))
            print("fast voice timing: models ready")
        except Exception as e:
            print("fast voice timing: models not fetched:", f"{type(e).__name__}: {e}"[:200])
            sys.exit(1)
        return
    if "--selftest" in sys.argv[1:]:                          # fastvoice.py --selftest <models folder>
        try:
            print("fast voice timing self-test:", json.dumps(selftest(os.path.join(args[0], "fast"))))
        except Exception as e:
            print("fast voice timing self-test FAILED:", f"{type(e).__name__}: {e}"[:300])
            sys.exit(1)
        return
    if "--serve" in sys.argv[1:]:                             # fastvoice.py --serve <models folder> [--port=5560] [--karaoke=name]
        opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
        names = tuple(x for x in opt.get("karaoke", "karaoke,karaoke.local").split(",") if x)
        serve(os.path.join(args[0], "fast"), int(opt.get("port", 5560)), names, opt.get("version"))
        return
    video, lyr, out = args[0], args[1], args[2]                # fastvoice.py <video> <lyrics.json> <out.json> [models] [--loose]
    models = os.path.join(args[3] if len(args) > 3 else ".", "fast")
    level = "below" if "--priority=below" in sys.argv[1:] else "idle"
    took = unthrottle(level)
    threads = next((int(a.split("=", 1)[1]) for a in sys.argv[1:] if a.startswith("--threads=") and a.split("=", 1)[1].isdigit()), None)
    try:
        with open(lyr, encoding="utf-8") as f:
            lines = json.load(f)                              # ["line", ...] or [[rough seconds or null, "line"], ...]
        rough = None
        if lines and isinstance(lines[0], list):
            rough, lines = [x[0] for x in lines], [x[1] for x in lines]
        res = align_song(video, lines, rough, threads, models, loose="--loose" in sys.argv[1:])
    except Exception as e:
        res = {"error": f"{type(e).__name__}: {e}"[:300]}
    res["mode"] = {"pri": level, "threads": threads, "set": took}      # how it was run: for the scorecard's timings
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f)


if __name__ == "__main__":
    if not new_home(sys.argv):
        main()
