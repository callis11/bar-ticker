"""Work out and save, per test song: the phoneme answers for a few set-ups, so alignment ideas can be tried in seconds."""
import os, sys, time, json
import numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv
from evaljam import songs, JAM
from tfbundle import read_checkpoint
OUT = "/tmp/jamcache"; os.makedirs(OUT, exist_ok=True)
v = read_checkpoint("/home/claude/research/dl/spleeter/model")
nets = [fv.load_unet(v, 0), fv.load_unet(v, 1)]
mtl = fv.load_acoustic("/home/claude/research/mtl/checkpoints/checkpoint_MTL")
base = fv.load_acoustic("/home/claude/research/mtl/checkpoints/checkpoint_Baseline", 41)
bdr = fv.load_acoustic("/home/claude/research/mtl/checkpoints/checkpoint_BDR", "boundary")
times = {}
for name in songs(sys.argv[1] if len(sys.argv) > 1 else "English"):
    if os.path.exists(f"{OUT}/{name}.npz"):
        continue
    t0 = time.time()
    wav = fv.decode(os.path.join(JAM, "mp3", name + ".mp3"))
    t1 = time.time()
    two, one = fv.separate(wav, nets, also_one=True)
    t2 = time.time()
    e_mtl, e_base, b = fv.posteriors_many(two, [mtl, base, bdr])
    t3 = time.time()
    e_mtl1, = fv.posteriors_many(one, [mtl])
    # the pitch head of the MTL model: how likely each moment has no sung note
    np.savez_compressed(f"{OUT}/{name}.npz", mtl=e_mtl, base=e_base, bdr=b, mtl1=e_mtl1, dur=wav.shape[1] / 44100)
    times[name] = [round(t1 - t0, 1), round(t2 - t1, 1), round(t3 - t2, 1)]
    print(name, times[name], flush=True)
json.dump(times, open(f"{OUT}/times.json", "w"))
