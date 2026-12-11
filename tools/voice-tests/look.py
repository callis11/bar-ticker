"""What the pretend PC says right now."""
import json, sys, urllib.request, os
meta = json.load(open("/tmp/l88/meta.json"))
st = json.load(urllib.request.urlopen("http://127.0.0.1:5557/status?grades=1", timeout=20))
v, f = st.get("voice") or {}, (st.get("voice") or {}).get("fast") or {}
print("slow: mode=%s done=%s backup_left=%s running=%r used=%s | fast: trusted=%s done=%s left=%s failed=%s used=%s running=%r\n   why: %s" % (
    v.get("slow"), v.get("done"), v.get("backup_left"), (v.get("running") or "")[:28], v.get("used"), f.get("trusted"), f.get("done"), f.get("left"), f.get("failed"), f.get("used"), (f.get("running") or "")[:28], f.get("why")))
print("held by the player if picked (fixable):", sorted(st.get("fixable") or []), "| voice_secs:", st.get("voice_secs"))
if "-v" in sys.argv:
    for base, m in sorted(meta.items(), key=lambda x: x[1]["k"]):
        c = json.load(open("/tmp/l88/pc/words-cache/%s.json" % m["key"]))
        fa, va = c.get("fa") or {}, c.get("va") or {}
        print("  %2d %-34s via=%-9s fast: %-22s slow: %-18s depth=%s" % (m["k"], base[:34], c.get("via") or "-",
              ("use=%r sure=%s" % (fa.get("use"), fa.get("sure")) if fa else "-") + (" ERR" if fa.get("error") else ""),
              ("use=%r took=%s" % (va.get("use"), va.get("took")) if va else "-"), c.get("depth")))
