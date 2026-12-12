#!/usr/bin/env python3
"""Moves the karaoke system out of bar-ticker into its own repository, callis11/barkaoke.

Two commands, run in this order (README.md next to this file has the whole procedure and the checks):

  python move.py new <full clone of bar-ticker> <empty folder>
      Builds the new repository in <empty folder>: the karaoke folders and notes WITH their history
      (git filter-repo), every address pointed at the new home, the two-home sync.ps1, apply.ps1 that installs it,
      the helper's follow-the-move step, a README. Ends with one commit on top. Nothing is pushed.

  python move.py old <bar-ticker working tree> <the folder built by "new">
      Changes the bar-ticker working tree: karaoke-pc/ keeps only the hand-over (apply.ps1), the frozen number,
      the frozen helper program and one-line forwarders; the rest is removed (it lives in the new home).
      Nothing is committed or pushed.

Both stop with an error rather than guess when a file doesn't look the way this script expects (the other chat
keeps working in these files).
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "files")
OLD = "callis11/bar-ticker/main/karaoke-pc"
NEW = "callis11/barkaoke/main/karaoke-pc"
MOVED_PATHS = ["karaoke-pc/", "tools/voice-tests/", "tools/away-test/", "tools/ps-check.py", "runpod/",
               "TASK-voice-timing.md", "TASK-borrow-words.md", "HANDOFF.md"]
PS1 = ["setup-windows.ps1", "setup-helper.ps1", "setup-spotify.ps1", "fix-pikaraoke-deps.ps1"]


def sh(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAILED: {' '.join(cmd)}\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    return r.stdout


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def patch(path, old, new, count=1):
    s = read(path)
    if s.count(old) != count:
        sys.exit(f"STOP: {path}: expected {count} of {old[:70]!r}, found {s.count(old)}. The file changed; look before moving.")
    write(path, s.replace(old, new))


HELPER_FOLLOWS = '''OLD_HOME = "callis11/bar-ticker/main/karaoke-pc"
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


'''


def new(src, out):
    if os.path.exists(out) and os.listdir(out):
        sys.exit(f"STOP: {out} is not empty")
    if sh("git", "rev-parse", "--is-shallow-repository", cwd=src).strip() != "false":
        sys.exit(f"STOP: {src} is a shallow clone: the history would be cut short. Use a full clone.")
    sh("git", "clone", "--no-local", src, out)
    version = int(read(os.path.join(out, "karaoke-pc", "pc-version.txt")).strip()) + 1
    args = ["git", "filter-repo", "--force"]
    for p in MOVED_PATHS:
        args += ["--path", p]
    sh(*args, cwd=out)
    k = os.path.join(out, "karaoke-pc")

    # every address of the karaoke folder -> the new home (scripts, notes, the test tools)
    changed = []
    for root, dirs, names in os.walk(out):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for n in names:
            p = os.path.join(root, n)
            try:
                s = read(p)
            except (UnicodeDecodeError, OSError):
                continue
            t = s.replace(OLD, NEW).replace("/home/claude/bar-ticker", "/home/claude/barkaoke")
            if t != s:
                write(p, t)
                changed.append(os.path.relpath(p, out))
    for must in ["karaoke-pc/apply.ps1", "karaoke-pc/sync.ps1", "karaoke-pc/update-now.ps1"] + ["karaoke-pc/" + n for n in PS1]:
        if must not in changed:
            sys.exit(f"STOP: {must} had no bar-ticker address in it. Look before moving.")

    # the 15-minute check: looks at the new home, with the old address as a safety net
    shutil.copy(os.path.join(FILES, "sync.ps1"), os.path.join(k, "sync.ps1"))

    # apply.ps1: says where its home is, and installs sync.ps1 (it never touched it before)
    ap = os.path.join(k, "apply.ps1")
    patch(ap, "# Every step is safe to repeat. Log: C:\\ProgramData\\karaoke\\update.log\n",
          "# Every step is safe to repeat. Log: C:\\ProgramData\\karaoke\\update.log\n"
          "# home: callis11/barkaoke  (github.com/callis11/barkaoke, folder karaoke-pc; it lived in callis11/bar-ticker until\n"
          "# Dec 12, 2026. The old place's apply.ps1 looks for the words on the line above before it hands over.)\n")
    patch(ap, 'Write-Host "apply: basics"\n', read(os.path.join(FILES, "sync-install.ps1")) + 'Write-Host "apply: basics"\n')
    if read(ap).count("callis11/bar-ticker/main/") != 3:   # what stays on the ticker's repository: the words engine's two
        sys.exit("STOP: apply.ps1 fetches something else from bar-ticker than expected. Look before moving.")   # files, the phone pages, the fonts
    patch(ap, 'Write-Host "apply: Spotify words engine (hears the TV through the U-Phono)"\n',
          'Write-Host "apply: Spotify words engine (hears the TV through the U-Phono)"\n'
          "# ticker.py, pictures.py and (further down) the two phone pages are the TICKER's files: they still live in\n"
          "# github.com/callis11/bar-ticker and are fetched from there. Making them this repository's own is the next step.\n")

    patch(os.path.join(k, "setup-helper.ps1"), "from the bar-ticker repo", "from the barkaoke repo")

    # the helper on the gaming PC follows the move by itself
    fv = os.path.join(k, "fastvoice.py")
    patch(fv, "def main():\n    args = [a for a in sys.argv[1:] if not a.startswith(\"--\")]\n",
          HELPER_FOLLOWS + "def main():\n    args = [a for a in sys.argv[1:] if not a.startswith(\"--\")]\n")
    patch(fv, 'if __name__ == "__main__":\n    main()\n', 'if __name__ == "__main__":\n    if not new_home(sys.argv):\n        main()\n')

    write(os.path.join(k, "pc-version.txt"), str(version))          # no line break at the end (sync.ps1 trims anyway)
    shutil.copy(os.path.join(FILES, "README-barkaoke.md"), os.path.join(out, "README.md"))
    write(os.path.join(out, ".gitignore"), "__pycache__/\n*.pyc\n")

    top = read(os.path.join(FILES, "handoff-top-barkaoke.md")).replace("@VERSION@", str(version))
    h = os.path.join(out, "HANDOFF.md")
    write(h, top + "\n---\n\n" + read(h))

    sh("git", "add", "-A", cwd=out)
    sh("git", "-c", "user.name=Claude", "-c", "user.email=noreply@anthropic.com", "commit", "-q", "-m",
       f"Barkaoke's own home: moved out of callis11/bar-ticker with its history (PC v{version})\n\n"
       "- every address points here; sync.ps1 checks this repository (the old address stays as a safety net) and\n"
       "  keeps everything apply.ps1 prints; apply.ps1 installs sync.ps1 after checking it\n"
       "- fastvoice.py: a helper set up before the move fetches this repository's copy by itself\n"
       "- README, and HANDOFF with the move at the top\n\n"
       "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>\n"
       "Claude-Session: https://claude.ai/code/session_01HYeaEXhAmuAD4uW4CAvTcF", cwd=out)
    sh("git", "branch", "-M", "main", cwd=out)
    print(f"built {out}: PC version {version}, {len(sh('git', 'log', '--oneline', cwd=out).splitlines())} commits, "
          f"{len(changed)} files had the old address")


def old(tree, built):
    k = os.path.join(tree, "karaoke-pc")
    version = read(os.path.join(built, "karaoke-pc", "pc-version.txt")).strip()
    if int(version) != int(read(os.path.join(k, "pc-version.txt")).strip()) + 1:
        sys.exit("STOP: bar-ticker's PC version moved on since the new repository was built. Build it again first.")
    # what stays, as a hand-over
    shutil.copy(os.path.join(FILES, "bridge-apply.ps1"), os.path.join(k, "apply.ps1"))
    shutil.copy(os.path.join(FILES, "sync.ps1"), os.path.join(k, "sync.ps1"))
    shutil.copy(os.path.join(FILES, "MOVED.md"), os.path.join(k, "MOVED.md"))
    write(os.path.join(k, "pc-version.txt"), version)
    for n in PS1:
        write(os.path.join(k, n), read(os.path.join(FILES, "stub.ps1")).replace("@NAME@", n))
    frozen = read(os.path.join(built, "karaoke-pc", "fastvoice.py"))
    if not frozen.startswith("#!/usr/bin/env python3\n"):
        sys.exit("STOP: fastvoice.py doesn't start the way this script expects")
    write(os.path.join(k, "fastvoice.py"), frozen.replace("#!/usr/bin/env python3\n",
          "#!/usr/bin/env python3\n"
          "# FROZEN COPY. The karaoke system lives in github.com/callis11/barkaoke since Dec 12, 2026: change it THERE.\n"
          "# This file stays only because a helper PC set up before the move downloads it at every start; started that\n"
          "# way it fetches the home's copy and runs that instead (new_home() below). See MOVED.md.\n", 1))
    # what moved
    gone = [f for f in sh("git", "ls-files", "karaoke-pc", "tools/voice-tests", "tools/away-test", "tools/ps-check.py",
                          "runpod", "TASK-voice-timing.md", "TASK-borrow-words.md", cwd=tree).splitlines()
            if f not in ["karaoke-pc/" + n for n in PS1 + ["apply.ps1", "sync.ps1", "pc-version.txt", "fastvoice.py", "MOVED.md"]]]
    sh("git", "rm", "-q", "--", *gone, cwd=tree)
    # the notes
    banner = read(os.path.join(FILES, "handoff-banner-bar-ticker.md")).replace("@VERSION@", version)
    h = os.path.join(tree, "HANDOFF.md")
    s = read(h)
    first = s.index("\n") + 1
    write(h, s[:first] + "\n" + banner + s[first:])
    r = os.path.join(tree, "README.md")
    s = read(r)
    if "karaoke-pc/GUIDE.md" in s:
        write(r, s.replace("`karaoke-pc/GUIDE.md`", "`karaoke-pc/GUIDE.md` in [callis11/barkaoke](https://github.com/callis11/barkaoke), "
                                                    "where the karaoke system lives since Dec 12, 2026")
                  .replace("`karaoke-pc/barkaoke.py` + `karaoke-pc/tv.html`", "`barkaoke.py` + `tv.html` (in callis11/barkaoke)"))
    sh("git", "add", "-A", "karaoke-pc", "HANDOFF.md", "README.md", cwd=tree)
    print(f"bar-ticker tree changed: {len(gone)} files removed (they live in barkaoke), hand-over in karaoke-pc/, PC version {version}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "new":
        new(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
    elif len(sys.argv) == 4 and sys.argv[1] == "old":
        old(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
    else:
        sys.exit(__doc__)
