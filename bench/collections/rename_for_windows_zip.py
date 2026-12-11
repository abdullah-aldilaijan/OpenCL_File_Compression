"""Rename names Windows' Explorer ZIP refuses (non-ASCII or '..'), deepest first.

python -I rename_for_windows_zip.py <EXPERIMENT-folder> <csv-out> [--apply]
Without --apply only lists what would change.
"""
import csv, os, re, sys

root, out_csv = os.path.abspath(sys.argv[1]), sys.argv[2]
apply = "--apply" in sys.argv
LONG = "\\\\?\\"


def bad(name):
    return ".." in name or any(not (0x20 <= ord(c) <= 0x7E) for c in name)


def fix(name):
    name = "".join(c if 0x20 <= ord(c) <= 0x7E else "_" for c in name)
    return re.sub(r"\.{2,}", lambda m: "_" * len(m.group(0)), name)


rows = []
for coll in sorted(os.listdir(root)):
    cpath = os.path.join(root, coll)
    if not os.path.isdir(cpath):
        continue
    for d, dirs, files in os.walk(LONG + cpath, topdown=False):  # deepest paths first
        for name in files + dirs:
            if not bad(name):
                continue
            new = fix(name)
            stem, ext = os.path.splitext(new) if name in files else (new, "")
            n = 0
            while os.path.exists(os.path.join(d, new)) or any(r[1] == d and r[3] == new for r in rows):
                n += 1
                new = f"{stem}_{n}{ext}"
            rows.append((coll, d, name, new))
            if apply:
                os.rename(os.path.join(d, name), os.path.join(d, new))

for coll in sorted({r[0] for r in rows}):
    print(coll, sum(r[0] == coll for r in rows))
print("total", len(rows))
if apply:
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["collection", "folder", "old_name", "new_name"])
        for coll, d, old, new in rows:
            w.writerow([coll, os.path.relpath(d[len(LONG):], os.path.join(root, coll)), old, new])
    print("wrote", out_csv)
else:
    for r in rows[:6]:
        print(" ", r[0][:13], "|", r[2], "->", r[3])
