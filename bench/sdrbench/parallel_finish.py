"""Finish one big .part file with N parallel Range requests, then append the pieces in order.

python -I -u parallel_finish.py <url> <part-file> <total-size> [N]
Each piece is <part>.segK (resumable). The .part ends at exactly <total-size> bytes; the normal
downloader then checks SHA-256 and renames it. Nothing downloaded is run.
"""
import os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

url, part, total = sys.argv[1], sys.argv[2], int(sys.argv[3])
n = int(sys.argv[4]) if len(sys.argv) > 4 else 16
UA = {"User-Agent": "sdrbench-downloader/1.0"}
have = os.path.getsize(part)
step = -(-(total - have) // n)
segs = [(k, have + k * step, min(total, have + (k + 1) * step) - 1) for k in range(n) if have + k * step < total]


def piece(seg):
    k, lo, hi = seg
    path = f"{part}.seg{k}"
    want = hi - lo + 1
    for attempt in range(30):
        got = os.path.getsize(path) if os.path.exists(path) else 0
        if got == want:
            return
        if got > want:
            os.remove(path); got = 0
        try:
            req = urllib.request.Request(url, headers={**UA, "Range": f"bytes={lo + got}-{hi}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    raise IOError(f"status {r.status}")
                with open(path, "ab") as f:
                    while c := r.read(4 << 20):
                        f.write(c)
        except Exception as e:
            print(f"  seg{k} retry: {e}", flush=True)
            time.sleep(min(30, 3 * (attempt + 1)))
    raise IOError(f"seg{k} failed")


def progress():
    while not done:
        got = have + sum(os.path.getsize(f"{part}.seg{k}") for k, _, _ in segs if os.path.exists(f"{part}.seg{k}"))
        print(f"  {got / 1e9:.2f} / {total / 1e9:.2f} GB", flush=True)
        time.sleep(60)


done = False
import threading
threading.Thread(target=progress, daemon=True).start()
t0 = time.time()
with ThreadPoolExecutor(len(segs)) as pool:
    list(pool.map(piece, segs))
done = True
with open(part, "ab") as out:
    for k, _, _ in segs:
        with open(f"{part}.seg{k}", "rb") as f:
            while c := f.read(16 << 20):
                out.write(c)
assert os.path.getsize(part) == total, os.path.getsize(part)
for k, _, _ in segs:
    os.remove(f"{part}.seg{k}")
print(f"pieces joined, {total} bytes ({(time.time() - t0) / 60:.1f} min)", flush=True)
