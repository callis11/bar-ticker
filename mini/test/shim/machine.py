# Test rig only.
resets = []
def reset():
    resets.append(1)
    raise SystemExit("reset")
