"""Compare two folders' file names and sizes, per top-level folder (read only).
python -I compare_trees.py <a> <b>"""
import os, sys

def listing(root):
    out = {}
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            out[os.path.relpath(p, root)] = os.path.getsize(p)
    return out

a, b = listing(sys.argv[1]), listing(sys.argv[2])
groups = sorted({k.split(os.sep)[0] if os.sep in k else "(top level)" for k in a.keys() | b.keys()})
bad = 0
for g in groups:
    ka = {k: v for k, v in a.items() if (k.split(os.sep)[0] if os.sep in k else "(top level)") == g}
    kb = {k: v for k, v in b.items() if (k.split(os.sep)[0] if os.sep in k else "(top level)") == g}
    miss = ka.keys() ^ kb.keys(); diff = [k for k in ka.keys() & kb.keys() if ka[k] != kb[k]]
    bad += len(miss) + len(diff)
    print(f"{g:28} files {len(ka):6} / {len(kb):6}  bytes {sum(ka.values()):>15,} / {sum(kb.values()):>15,}  "
          f"missing {len(miss)}  size-diff {len(diff)}")
print("MATCH" if bad == 0 else f"PROBLEMS: {bad}")
