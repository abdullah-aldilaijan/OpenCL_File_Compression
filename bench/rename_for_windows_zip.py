"""Renames file and folder names that Windows' own ZIP (Explorer, zipfldr.dll) refuses.

python -I rename_for_windows_zip.py <EXPERIMENT-folder> <renamed_for_windows_zip.csv> [--dry]

Rule: in each name, every character outside ASCII 0x20-0x7E becomes "_", and every run of 2 or more
dots becomes the same number of "_". If the new name already exists, "_1", "_2"... goes before the
extension. Deepest paths first. Every rename is written to the CSV (collection, folder, old name,
new name); afterwards no name with ".." or non-ASCII characters may be left.
"""
import csv, os, re, sys


def fixed(name):
    name = "".join(ch if 0x20 <= ord(ch) <= 0x7E else "_" for ch in name)
    return re.sub(r"\.{2,}", lambda m: "_" * len(m.group(0)), name)


def bad(name):
    return fixed(name) != name


def main():
    root, out_csv = os.path.normpath(sys.argv[1]), sys.argv[2]
    dry = "--dry" in sys.argv
    rows = []
    for coll in sorted(os.listdir(root)):
        top = os.path.join(root, coll)
        if not os.path.isdir(top):
            continue
        for d, ds, fs in os.walk(top, topdown=False):  # deepest paths first
            for n in sorted(fs) + sorted(ds):
                if not bad(n):
                    continue
                new = fixed(n)
                stem, ext = os.path.splitext(new)
                k = 0
                while os.path.exists(os.path.join(d, new)) or any(
                        r[1] == os.path.relpath(d, top) and r[3] == new for r in rows if r[0] == coll):
                    k += 1
                    new = f"{stem}_{k}{ext}"
                if not dry:
                    os.rename(os.path.join(d, n), os.path.join(d, new))
                rows.append((coll, os.path.relpath(d, top), n, new))
    if not dry:
        with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["collection", "folder", "old_name", "new_name"])
            w.writerows(rows)
    per = {}
    for r in rows:
        per[r[0]] = per.get(r[0], 0) + 1
    print(("would rename" if dry else "renamed"), len(rows), per)
    left = sum(bad(n) for c in os.listdir(root) if os.path.isdir(os.path.join(root, c))
               for _, ds, fs in os.walk(os.path.join(root, c)) for n in ds + fs)
    print("names with '..' or non-ASCII left:", left)
    return rows


rows = main()
if "--dry" in sys.argv:
    for r in rows:
        print(ascii(r[2]), "->", ascii(r[3]))
