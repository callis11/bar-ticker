import json, sys, difflib, re
A, B = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
vol = lambda s: re.sub(r"\d+:\d\d(:\d\d)?|\d+(\.\d+)? ?(GB|MB|%|s\b|°)|\b\d+\b", "~", s)
for key in A:
    a, b = A[key], B.get(key)
    if not b: print(key, "MISSING after"); continue
    va, vb = {k for k, v in a["ids"].items() if v}, {k for k, v in b["ids"].items() if v}
    mv = [(k, a["box"][k], b["box"][k]) for k in sorted(va & vb) if a["box"][k] != b["box"][k]]
    ta, tb = [vol(x) for x in a["text"].split("\n")], [vol(x) for x in b["text"].split("\n")]
    d = [l for l in difflib.unified_diff(ta, tb, "a", "b", lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    el = [l for l in difflib.unified_diff(a["all"], b["all"], "a", "b", lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    btn = [x for x in difflib.unified_diff(a["buttons"], b["buttons"], lineterm="", n=0) if not x.startswith(("---", "+++", "@@"))]
    print("%-14s ids gone %s | only before on screen %s | only after %s | boxes moved %d | text lines differ %d | elements differ %d of %d | buttons differ %d | errors after %d" % (
        key, sorted(set(a["ids"]) - set(b["ids"]))[:6], sorted(va - vb)[:6], sorted(vb - va)[:6], len(mv), len(d), len(el), len(a["all"]), len(btn), len(b["errors"])))
    if "-v" in sys.argv:
        for m in mv[:6]: print("     moved", m)
        for l in d[:8]: print("     text", l[:150])
        for l in el[:8]: print("     elem", l[:150])
        for l in btn[:6]: print("     btn", l[:100])
