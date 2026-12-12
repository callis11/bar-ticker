"""Syntax check for the Windows scripts (*.ps1) when PowerShell itself can't be run (it can't in the cloud workspace).

  pip install tree-sitter tree-sitter-powershell
  python tools/ps-check.py karaoke-pc/apply.ps1 [more files]

It is NOT PowerShell's own parser: it has a few false alarms (listed below, each seen on files that run fine on
the real PC) and it says nothing about whether a script does the right thing. It does catch a missing bracket,
quote or brace. Exit code 1 when a file has a problem that isn't a known false alarm.
"""
import sys
import tree_sitter_powershell as tsp
from tree_sitter import Language, Parser

# lines the checker trips on although they run fine on the real PCs (seen Dec 11-12, 2026):
KNOWN = (b"Get-Process yt-dlp, ffmpeg -ErrorAction",          # a name with a dash in a list
         b'"$(& nvidia-smi --query-gpu=name')                  # & inside "$( )" (setup-helper.ps1 ran on the gaming PC)


def problems(src):
    out = []

    def walk(n):
        if n.type == "ERROR" or n.is_missing:
            out.append((n.start_point[0] + 1, n.type, src[n.start_byte:n.end_byte][:70]))
        for c in n.children:
            walk(c)

    walk(Parser(Language(tsp.language())).parse(src).root_node)
    return out


if __name__ == "__main__":
    bad = 0
    for path in sys.argv[1:]:
        src = open(path, "rb").read()
        found = problems(src)
        lines = src.splitlines()
        real = [p for p in found if not any(k in lines[p[0] - 1] for k in KNOWN)]
        print(f"{path}: {len(src.splitlines())} lines, {len(real)} problems, {len(found) - len(real)} known false alarms")
        for line, kind, text in real:
            print(f"   line {line}: {kind} {text!r}")
        bad += len(real)
    sys.exit(1 if bad else 0)
