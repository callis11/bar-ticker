"""Prototype of the fast voice timing: U-Net separation (Spleeter 2stems weights, no TensorFlow) -> phoneme
posteriorgram (LyricsAlignment-MTL acoustic model) -> forced alignment. Research copy; the PC version lives in the repo."""
import os
import re
import subprocess
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tfbundle import read_checkpoint  # noqa: E402

SR = 44100
N_FFT, HOP, BINS, PATCH = 4096, 1024, 1024, 512


def decode(path, rate=SR, channels=2):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
    a = np.frombuffer(raw, dtype=np.float32)
    return a[: len(a) // channels * channels].reshape(-1, channels).T.copy()


# ---------- 1. the singer alone: Spleeter's U-Net ----------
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

    def forward(self, x):                                     # [batch, 2, time 512, bins 1024] magnitudes
        skips, h = [], x
        for conv, bn in zip(self.down, self.dbn):
            c = conv(F.pad(h, (1, 2, 1, 2)))                  # TensorFlow's "same" padding for stride 2
            skips.append(c)
            h = F.leaky_relu(bn(c), 0.2)
        h = skips[5]
        for i, (up, bn) in enumerate(zip(self.up, self.ubn)):
            u = bn(F.relu(up(h)[:, :, 1:-2, 1:-2]))
            h = torch.cat([skips[4 - i], u], 1) if i < 5 else u
        return torch.sigmoid(self.last(h)) * x


def load_unet(vars_, n):
    """The n-th U-Net in the checkpoint (0 = vocals, 1 = accompaniment)."""
    def name(kind, k):
        return kind + ("_%d" % k if k else "")
    net = UNet()
    sd = {}
    for i in range(6):
        k = n * 7 + i
        sd[f"down.{i}.weight"] = vars_[name("conv2d", k) + "/kernel"].transpose(3, 2, 0, 1)
        sd[f"down.{i}.bias"] = vars_[name("conv2d", k) + "/bias"]
        for j, (mod, kk) in enumerate((("dbn", n * 12 + i), ("ubn", n * 12 + 6 + i))):
            b = name("batch_normalization", kk)
            sd[f"{mod}.{i}.weight"], sd[f"{mod}.{i}.bias"] = vars_[b + "/gamma"], vars_[b + "/beta"]
            sd[f"{mod}.{i}.running_mean"], sd[f"{mod}.{i}.running_var"] = vars_[b + "/moving_mean"], vars_[b + "/moving_variance"]
        t = name("conv2d_transpose", n * 6 + i)
        sd[f"up.{i}.weight"] = vars_[t + "/kernel"].transpose(3, 2, 0, 1)
        sd[f"up.{i}.bias"] = vars_[t + "/bias"]
    sd["last.weight"] = vars_[name("conv2d", n * 7 + 6) + "/kernel"].transpose(3, 2, 0, 1)
    sd["last.bias"] = vars_[name("conv2d", n * 7 + 6) + "/bias"]
    net.load_state_dict({k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in sd.items()}, strict=False)
    return net.eval()


def separate(wav, nets, batch=4, also_one=False):
    """wav [2, samples] at 44.1 kHz -> the singer alone, mono at 22.05 kHz. nets = [vocals] or [vocals, accompaniment]:
    with both, the vocals are the share of the mix the two nets agree is voice (Spleeter's own way); with one, the
    vocals net's estimate is used as it is (half the work)."""
    win = torch.hann_window(N_FFT)
    X = torch.stft(torch.from_numpy(wav), N_FFT, HOP, window=win, return_complex=True)    # [2, 2049, T]
    T = X.shape[-1]
    mag = X[:, :BINS].abs().permute(0, 2, 1)                  # [2, T, 1024]
    pad = (-T) % PATCH
    mag = F.pad(mag, (0, 0, 0, pad))
    patches = mag.reshape(2, -1, PATCH, BINS).permute(1, 0, 2, 3)   # [n, 2, 512, 1024]
    outs = [[] for _ in nets]
    with torch.no_grad():
        for a in range(0, patches.shape[0], batch):
            for k, net in enumerate(nets):
                outs[k].append(net(patches[a:a + batch]))
    est = [torch.cat(o).permute(1, 0, 2, 3).reshape(2, -1, BINS)[:, :T] for o in outs]   # [2, T, 1024]

    def back(mask):
        V = (X[:, :BINS] * mask.permute(0, 2, 1)).mean(0)     # mono, [1024, T]
        V = torch.cat([V, torch.zeros(1, T, dtype=V.dtype)])  # 1025 bins = a 2048-point transform at half the rate
        return (torch.istft(V, N_FFT // 2, HOP // 2, window=torch.hann_window(N_FFT // 2), length=wav.shape[1] // 2) * 0.5).numpy()
    one = est[0] / (mag[:, :T] + 1e-8)
    if len(est) == 2:
        v2, a2 = est[0] ** 2, est[1] ** 2
        two = (v2 + 5e-11) / (v2 + a2 + 1e-10)
        return (back(two), back(one)) if also_one else back(two)
    return back(one)


# ---------- 2. which sound is sung when: the MTL acoustic model (Huang, Benetos, Ewert 2022; MIT) ----------
PHONES = ['AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'B', 'CH', 'D', 'DH', 'EH', 'ER', 'EY', 'F', 'G', 'HH', 'IH', 'IY',
          'JH', 'K', 'L', 'M', 'N', 'NG', 'OW', 'OY', 'P', 'R', 'S', 'SH', 'T', 'TH', 'UH', 'UW', 'V', 'W', 'Y',
          'Z', 'ZH', ' ']
BLANK = 40
STEP = 256 / 22050 * 3                                        # seconds per answer (about 29 a second)


class ResCNN(nn.Module):
    def __init__(self, ch=32, feats=128):
        super().__init__()
        self.cnn1, self.cnn2 = nn.Conv2d(ch, ch, 3, 1, 1), nn.Conv2d(ch, ch, 3, 1, 1)
        self.n1, self.n2 = nn.LayerNorm(feats), nn.LayerNorm(feats)

    def norm(self, n, x):
        return n(x.transpose(2, 3)).transpose(2, 3)

    def forward(self, x):
        r = x
        x = self.cnn1(F.gelu(self.norm(self.n1, x)))
        x = self.cnn2(F.gelu(self.norm(self.n2, x)))
        return x + r


class Acoustic(nn.Module):
    def __init__(self, n_class=(41, 47), dim=256):
        super().__init__()
        self.n_class = n_class
        self.first = nn.Conv2d(1, 32, 3, 1, 1)
        self.res = ResCNN()
        self.fc = nn.Linear(32 * 64, dim)
        self.l1 = nn.LSTM(dim, dim, batch_first=True, bidirectional=True)
        self.l2 = nn.LSTM(dim * 2, dim, bidirectional=True)
        self.l3 = nn.LSTM(dim * 2, dim, bidirectional=True)
        self.out = nn.Linear(dim * 2, n_class[0] * n_class[1] if isinstance(n_class, tuple) else n_class)

    def front(self, mel):                                     # [1, 1, 128, T] -> [1, T/3, 256]
        x = F.max_pool2d(self.res(F.relu(self.first(mel))), (2, 3))
        return self.fc(x.flatten(1, 2).transpose(1, 2))

    def back(self, x):                                        # [1, T', 256] -> log-probabilities [T', 41]
        x, _ = self.l1(x)
        x, _ = self.l2(x)                                     # as published: these two see each moment by itself
        x, _ = self.l3(x)
        x = self.out(x)[0]
        if isinstance(self.n_class, tuple):
            x = x.view(-1, *self.n_class).sum(2)
        return F.log_softmax(x, 1)


class Boundary(Acoustic):
    """Where a new line starts (probability per answer): the small helper model from the same paper."""
    def __init__(self):
        super().__init__(1, 32)

    def back(self, x):
        x, _ = self.l1(x)
        x, _ = self.l2(x)
        x, _ = self.l3(x)
        return torch.sigmoid(self.out(x)[0, :, 0])


def load_acoustic(path, n_class=(41, 47)):
    sd = torch.load(path, map_location="cpu", weights_only=True)["model_state_dict"]
    ren = {"cnn_layers.0.": "first.", "rescnn_layers.0.cnn1.": "res.cnn1.", "rescnn_layers.0.cnn2.": "res.cnn2.",
           "rescnn_layers.0.layer_norm1.layer_norm.": "res.n1.", "rescnn_layers.0.layer_norm2.layer_norm.": "res.n2.",
           "fully_connected.": "fc.", "bilstm.0.BiLSTM.": "l1.", "bilstm.1.BiLSTM.": "l2.", "bilstm.2.BiLSTM.": "l3.",
           "bilstm_layers.0.BiLSTM.": "l1.", "bilstm_layers.1.BiLSTM.": "l2.", "bilstm_layers.2.BiLSTM.": "l3.",
           "classifier.0.": "out."}
    new = {}
    for k, v in sd.items():
        k = k[7:] if k.startswith("module.") else k
        for a, b in ren.items():
            if k.startswith(a):
                new[b + k[len(a):]] = v
                break
        else:
            raise KeyError(k)
    net = Boundary() if n_class == "boundary" else Acoustic(n_class)
    net.load_state_dict(new)
    return net.eval()


def mel_bank(sr=22050, n_fft=512, n_mels=128):
    """torchaudio's default mel filters (HTK scale, no normalising): [n_fft/2+1, n_mels]."""
    freqs = torch.linspace(0, sr // 2, n_fft // 2 + 1)
    m = torch.linspace(0.0, 2595.0 * np.log10(1.0 + (sr / 2) / 700.0), n_mels + 2)
    f = 700.0 * (10.0 ** (m / 2595.0) - 1.0)
    d = f[1:] - f[:-1]
    sl = f[None, :] - freqs[:, None]
    return torch.clamp(torch.minimum(-sl[:, :-2] / d[:-1], sl[:, 2:] / d[1:]), min=0.0)


def posteriors_many(voice, nets, piece=2580, edge=12):
    """As posteriors(), for several models at once over the same sound."""
    y = torch.from_numpy(voice)
    S = torch.stft(y, 512, 256, window=torch.hann_window(512), return_complex=True).abs() ** 2
    mel = (S.T @ mel_bank()).T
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
            out.append(net.back(torch.cat(feats)[None]).numpy()[:n])
    return out


def posteriors(voice, net, piece=2580, edge=12):
    """voice (mono, 22.05 kHz) -> log-probabilities [answers, 41]. The first layers are run in pieces (they only look
    a few frames to each side) so a long song doesn't need gigabytes; the layer that looks along the whole song
    then runs once over all of it."""
    y = torch.from_numpy(voice)
    S = torch.stft(y, 512, 256, window=torch.hann_window(512), return_complex=True).abs() ** 2     # [257, T]
    mel = (S.T @ mel_bank()).T                                # [128, T]
    T = mel.shape[1]
    feats = []
    with torch.no_grad():
        for a in range(0, T, piece):                          # piece and edge are multiples of 3 (the pooling step)
            lo, hi = max(0, a - edge), min(T, a + piece + edge)
            f = net.front(mel[None, None, :, lo:hi])[0]
            f0 = (a - lo) // 3
            feats.append(f[f0:f0 + (min(T, a + piece) - a) // 3])
        lp = net.back(torch.cat(feats)[None])
    n = int(len(voice) / 22050 // STEP)
    return lp.numpy()[:n]


# ---------- 3. words -> sounds ----------
class Sounds:
    """How each word is said, as the 39 sounds the model knows: the CMU pronouncing dictionary for known words, and
    for the rest (names, slang, made-up words) the small spelling-to-sound network that ships inside g2p_en."""
    P = ["<pad>", "<unk>", "<s>", "</s>"] + ['AA0', 'AA1', 'AA2', 'AE0', 'AE1', 'AE2', 'AH0', 'AH1', 'AH2', 'AO0', 'AO1', 'AO2',
         'AW0', 'AW1', 'AW2', 'AY0', 'AY1', 'AY2', 'B', 'CH', 'D', 'DH', 'EH0', 'EH1', 'EH2', 'ER0', 'ER1', 'ER2', 'EY0', 'EY1',
         'EY2', 'F', 'G', 'HH', 'IH0', 'IH1', 'IH2', 'IY0', 'IY1', 'IY2', 'JH', 'K', 'L', 'M', 'N', 'NG', 'OW0', 'OW1', 'OW2',
         'OY0', 'OY1', 'OY2', 'P', 'R', 'S', 'SH', 'T', 'TH', 'UH0', 'UH1', 'UH2', 'UW', 'UW0', 'UW1', 'UW2', 'V', 'W', 'Y', 'Z', 'ZH']
    G = ["<pad>", "<unk>", "</s>"] + list("abcdefghijklmnopqrstuvwxyz")

    def __init__(self):
        import importlib.util
        import cmudict
        self.cmu = cmudict.dict()
        spec = importlib.util.find_spec("g2p_en")             # only its weights file is used (importing it needs nltk data)
        self.v = dict(np.load(os.path.join(list(spec.submodule_search_locations)[0], "checkpoint20.npz")))
        self.memo = {}

    @staticmethod
    def _cell(x, h, w_ih, w_hh, b_ih, b_hh):
        a, b = x @ w_ih.T + b_ih, h @ w_hh.T + b_hh
        k = a.shape[-1] * 2 // 3
        rz = 1 / (1 + np.exp(-(a[:, :k] + b[:, :k])))
        r, z = np.split(rz, 2, -1)
        return (1 - z) * np.tanh(a[:, k:] + r * b[:, k:]) + z * h

    def guess(self, word):
        v = self.v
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
            p = self.cmu.get(w)
            if p:
                p = p[0]
            else:
                bare, p = w.strip("'"), None
                if w.endswith("in'") and self.cmu.get(bare + "g"):                   # lovin' -> loving, with the n sound
                    p = self.cmu[bare + "g"][0][:-1] + ["N"]
                if p is None:
                    p = (self.cmu.get(bare) or [None])[0]
                if p is None:
                    p = self.guess(re.sub(r"[^a-z]", "", w)) if re.search(r"[a-z]", w) else []
            self.memo[w] = [x.rstrip("012") for x in p if x.rstrip("012") in PHONES]
        return self.memo[w]


_SOUNDS = []


def phones_for(lines):
    """Lyric lines -> ([class per sound, with the word-gap class between words], [(line no., word no.) per sound])."""
    if not _SOUNDS:
        _SOUNDS.append(Sounds())
    idx = {p: i for i, p in enumerate(PHONES)}
    toks, owner = [], []
    for li, line in enumerate(lines):
        words = re.sub(r"[^a-z' ]+", " ", str(line).lower().replace("\u2019", "'")).split()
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


# ---------- 4. lay the sounds over the song (same as voicealign.viterbi) ----------
def viterbi(E, toks, blank, window=None, extra=None):
    """extra = (which letters start a line [bool per letter], a bonus per frame): added while the path sits on those letters."""
    T, S = E.shape[0], len(toks)
    if S == 0 or T < S:
        return None
    y = np.asarray(toks)
    st = np.full(2 * S + 1, blank)
    st[1::2] = y
    skip = np.zeros(2 * S + 1, dtype=bool)
    skip[3::2] = y[1:] != y[:-1]
    NEG = np.float32(-1e30)
    cur = np.full(2 * S + 1, NEG, dtype=np.float32)
    cur[0], cur[1] = E[0, blank], E[0, st[1]]
    back = np.zeros((T, 2 * S + 1), dtype=np.uint8)
    xm = None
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
        lo[2::2], hi[0:-1:2] = w[:, 0], w[:, 1]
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


def lines_from(spans, owner, lines, frame, heard=0.25):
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
        o["conf"] = round(float(np.mean(np.asarray(p) >= heard)), 3) if p else 0.0
        o["words"] = [[float(a), float(b)] for a, b in (w for w in o["words"] if w)]
    return out


class Fast:
    def __init__(self, spleeter_prefix, mtl_path, both=True, n_class=(41, 47)):
        t = time.time()
        v = read_checkpoint(spleeter_prefix)
        self.nets = [load_unet(v, 0)] + ([load_unet(v, 1)] if both else [])
        self.ac = load_acoustic(mtl_path, n_class)
        self.load_secs = time.time() - t

    def run(self, path, lines):
        t0 = time.time()
        wav = decode(path)
        t1 = time.time()
        voice = separate(wav, self.nets)
        t2 = time.time()
        E = posteriors(voice, self.ac)
        t3 = time.time()
        toks, owner = phones_for(lines)
        sp = viterbi(E, toks, BLANK)
        t4 = time.time()
        if sp is None:
            return {"error": "the lyrics don't fit"}
        res = lines_from(sp, owner, lines, STEP)
        return {"lines": res, "secs": {"decode": round(t1 - t0, 1), "separate": round(t2 - t1, 1), "listen": round(t3 - t2, 1),
                                        "align": round(t4 - t3, 1)}, "dur": round(wav.shape[1] / SR, 1), "voice": voice, "E": E}
