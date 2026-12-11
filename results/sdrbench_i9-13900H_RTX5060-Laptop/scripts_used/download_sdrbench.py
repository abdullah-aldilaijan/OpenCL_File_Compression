"""Download SDRBench datasets into <data-root>\\<dataset>\\, restartable.

python -I -u download_sdrbench.py <data-root> list
python -I -u download_sdrbench.py <data-root> get <dataset> [<dataset> ...]

Hugging Face datasets (sdrbench/<name>): every file is listed from the API (following Link: rel="next"),
written as <file>.part, and renamed only when its size matches and, for LFS files, its SHA-256 matches
lfs.oid. NSTX GPI and Brown Samples come from the SDRBench Globus server (size checked; Brown is unpacked
with tarfile filter="data" and the .tar.gz deleted). Finished files are skipped. 12 downloads at once.
Nothing downloaded is ever run.
"""
import hashlib, json, os, re, sys, tarfile, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HF = ["exaalt", "basilisk-turbulence", "cesm-atm", "hacc", "exafel", "nyx", "hurricane-isabel", "miranda",
      "nwchem", "qmcpack", "s3d", "xgc", "scale-letkf"]
GLOBUS = "https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/"
EXTRA = {
    "nstx-gpi": [("NSTX_GPI/nstx_data_ornl_demo.bp", "nstx_data_ornl_demo.bp", 4442425977), ("NSTX_GPI/template_data.txt", "template_data.txt", None)],
    "brown-samples": [("brown_synth/SDRBENCH-BROWN-33554433.tar.gz", "SDRBENCH-BROWN-33554433.tar.gz", 556422630)],
}
UA = {"User-Agent": "sdrbench-downloader/1.0"}
WORKERS = 12


def get(url, headers=None, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=timeout)


def hf_list(name):
    url = f"https://huggingface.co/api/datasets/sdrbench/{name}/tree/main?recursive=true"
    files = []
    while url:
        with get(url) as r:
            files += [e for e in json.load(r) if e.get("type") == "file" and e["path"] != ".gitattributes"]
            m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link", "") or "")
            url = m.group(1) if m else None
    out = []
    for e in files:
        lfs = e.get("lfs") or {}
        out.append({"url": f"https://huggingface.co/datasets/sdrbench/{name}/resolve/main/" + urllib.parse.quote(e["path"]),
                    "rel": e["path"], "size": lfs.get("size", e.get("size")), "sha256": lfs.get("oid")})
    return out


def plan(name):
    if name in HF:
        return hf_list(name)
    return [{"url": GLOBUS + u, "rel": rel, "size": size, "sha256": None} for u, rel, size in EXTRA[name]]


def sha256(path):
    h, buf = hashlib.sha256(), bytearray(16 << 20)
    with open(path, "rb", buffering=0) as f:
        while n := f.readinto(buf):
            h.update(memoryview(buf)[:n])
    return h.hexdigest()


BIG = 256 << 20   # files with more than this left come down in PIECES parallel Range requests
PIECES = 8


def ranged(url, part, have, total):
    """Fetch bytes have..total-1 as PIECES parallel ranges (<part>.segK, resumable), then append them to part."""
    step = -(-(total - have) // PIECES)
    segs = [(k, have + k * step, min(total, have + (k + 1) * step) - 1) for k in range(PIECES) if have + k * step < total]

    def piece(seg):
        k, lo, hi = seg
        path, want = f"{part}.seg{k}", hi - lo + 1
        for attempt in range(30):
            got = os.path.getsize(path) if os.path.exists(path) else 0
            if got == want:
                return
            if got > want:
                os.remove(path); got = 0
            try:
                with get(url, {"Range": f"bytes={lo + got}-{hi}"}, timeout=60) as r:
                    if r.status != 206:
                        raise IOError(f"status {r.status}")
                    with open(path, "ab") as f:
                        while c := r.read(4 << 20):
                            f.write(c)
            except Exception:
                time.sleep(min(30, 3 * (attempt + 1)))
        raise IOError(f"piece {k} failed")

    with ThreadPoolExecutor(len(segs)) as pool:
        list(pool.map(piece, segs))
    with open(part, "ab") as out:
        for k, _, _ in segs:
            with open(f"{part}.seg{k}", "rb") as f:
                while c := f.read(16 << 20):
                    out.write(c)
    for k, _, _ in segs:
        os.remove(f"{part}.seg{k}")


def fetch(item, dest):
    target = os.path.join(dest, *item["rel"].split("/"))
    if os.path.exists(target):
        return "skip", item, 0
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".part"
    for attempt in range(8):
        try:
            have = os.path.getsize(part) if os.path.exists(part) else 0
            if item["size"] is not None and have > item["size"]:
                os.remove(part); have = 0
            if item["size"] is not None and item["size"] - have > BIG:
                ranged(item["url"], part, have, item["size"])
            elif item["size"] is None or have < item["size"]:
                hdr = {"Range": f"bytes={have}-"} if have else {}
                with get(item["url"], hdr, timeout=120) as r:
                    if have and r.status != 206:
                        have = 0
                    with open(part, "ab" if have else "wb") as f:
                        while chunk := r.read(8 << 20):
                            f.write(chunk)
            size = os.path.getsize(part)
            if item["size"] is not None and size != item["size"]:
                raise IOError(f"size {size} != {item['size']}")
            if item["sha256"] and sha256(part) != item["sha256"]:
                os.remove(part)
                raise IOError("SHA-256 mismatch")
            os.replace(part, target)
            return "ok", item, size
        except Exception as e:
            err = e
            time.sleep(min(60, 5 * (attempt + 1)))
    return f"FAILED {err}", item, 0


def main():
    root, cmd, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd == "list":
        tot = 0
        for n in HF + list(EXTRA):
            p = plan(n)
            b = sum(i["size"] or 0 for i in p)
            tot += b
            bad = [i["rel"] for i in p if ".." in i["rel"] or any(not 0x20 <= ord(c) <= 0x7E for c in i["rel"])]
            print(f"{n:22} {len(p):5} files {b / 1e9:8.1f} GB  no-sha: {sum(1 for i in p if not i['sha256'])}  odd names: {len(bad)}", flush=True)
        print(f"total {tot / 1e9:.1f} GB")
        return
    for n in names:
        dest = os.path.join(root, n)
        items = plan(n)
        total = sum(i["size"] or 0 for i in items)
        print(f"== {n}: {len(items)} files, {total / 1e9:.1f} GB", flush=True)
        t0, done_b, fails = time.time(), 0, []
        with ThreadPoolExecutor(WORKERS) as pool:
            for k, (st, item, size) in enumerate(pool.map(lambda i: fetch(i, dest), items), 1):
                done_b += size
                if st.startswith("FAILED"):
                    fails.append((item["rel"], st))
                if st != "skip" or k == len(items):
                    el = time.time() - t0
                    print(f"  [{k}/{len(items)}] {st:4} {item['rel'][:60]} | {done_b / 1e6 / max(el, 1):.0f} MB/s", flush=True)
        if n == "brown-samples" and not fails:
            tgz = os.path.join(dest, "SDRBENCH-BROWN-33554433.tar.gz")
            if os.path.exists(tgz):
                with tarfile.open(tgz) as t:
                    t.extractall(dest, filter="data")
                os.remove(tgz)
                print("  unpacked and deleted the .tar.gz", flush=True)
        print(f"== {n} {'FAILED: ' + str(fails) if fails else 'complete'} ({(time.time() - t0) / 60:.1f} min)", flush=True)


main()
