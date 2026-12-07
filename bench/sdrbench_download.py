"""Downloads every SDRBench dataset: the 13 mirrored on Hugging Face (unpacked files, each checked
against its SHA-256) plus NSTX GPI and Brown Samples from the SDRBench Globus server.

python -I -u sdrbench_download.py <dest-root> [workers]

Layout: <dest-root>\\<dataset>\\<path as on Hugging Face>. Each file is written to "<name>.part" and
renamed only when complete (and, for Hugging Face LFS files, when its SHA-256 matches). Finished
files are skipped, so running it again continues. Nothing downloaded is executed; the Brown
tar.gz is unpacked with tarfile's "data" filter and then deleted.
"""
import hashlib, json, os, sys, tarfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

UA = {"User-Agent": "bench-client"}
EXTRA = [  # (dataset, relative path, url) not on Hugging Face
    ("nstx-gpi", "nstx_data_ornl_demo.bp",
     "https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/NSTX_GPI/nstx_data_ornl_demo.bp"),
    ("nstx-gpi", "template_data.txt",
     "https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/NSTX_GPI/template_data.txt"),
    ("brown-samples", "SDRBENCH-BROWN-33554433.tar.gz",
     "https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/brown_synth/SDRBENCH-BROWN-33554433.tar.gz"),
]


def get_json(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120)
    return json.load(r), r.headers.get("Link", "")


def hf_files():
    out = []
    ids = [d["id"] for d in get_json("https://huggingface.co/api/datasets?author=sdrbench&limit=100")[0]]
    for ds in sorted(ids):
        name = ds.split("/")[1]
        url = f"https://huggingface.co/api/datasets/{ds}/tree/main?recursive=true"
        while url:
            items, link = get_json(url)
            for f in items:
                if f["type"] == "file" and f["path"] != ".gitattributes":
                    lfs = f.get("lfs") or {}
                    out.append((name, f["path"], f"https://huggingface.co/datasets/{ds}/resolve/main/{f['path']}",
                                lfs.get("size", f.get("size")), lfs.get("oid")))
            url = link.split("<")[1].split(">")[0] if 'rel="next"' in link else None
    return out


def fetch(root, name, rel, url, size, sha):
    dest = os.path.join(root, name, *rel.split("/"))
    if rel.endswith(".tar.gz") and os.path.exists(dest + ".unpacked"):
        return 0, None
    if os.path.exists(dest) and (size is None or os.path.getsize(dest) == size):
        return 0, None
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    for attempt in range(6):
        try:
            h = hashlib.sha256()
            got = 0
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r, open(part, "wb") as f:
                while True:
                    b = r.read(8 << 20)
                    if not b:
                        break
                    f.write(b)
                    h.update(b)
                    got += len(b)
            if size is not None and got != size:
                raise IOError(f"size {got} != {size}")
            if sha and h.hexdigest() != sha:
                raise IOError("sha256 mismatch")
            os.replace(part, dest)
            return got, None
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            time.sleep(10 * (attempt + 1))
    return 0, f"{name}/{rel}: {err}"


def main():
    root = os.path.normpath(sys.argv[1])
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    files = hf_files() + [(n, r, u, None, None) for n, r, u in EXTRA]
    total = sum(s or 0 for *_, s, _ in files) + 4442425977 + 556422630
    print(f"{len(files)} files, about {total / 1e9:.1f} GB", flush=True)
    done_bytes, errors, n, t0 = 0, [], 0, time.time()
    # Largest first, so the long downloads overlap with the many small ones.
    files.sort(key=lambda f: -(f[3] or 0))
    with ThreadPoolExecutor(workers) as pool:
        futs = [pool.submit(fetch, root, *f) for f in files]
        for fu in as_completed(futs):
            got, err = fu.result()
            n += 1
            done_bytes += got
            if err:
                errors.append(err)
                print("ERROR", err, flush=True)
            if n % 25 == 0 or n == len(files):
                el = time.time() - t0
                print(f"[{n}/{len(files)}] {done_bytes / 1e9:.1f} GB this session, {done_bytes / 1e6 / max(el, 1):.0f} MB/s, "
                      f"{time.strftime('%H:%M:%S')}", flush=True)
    tgz = os.path.join(root, "brown-samples", "SDRBENCH-BROWN-33554433.tar.gz")
    if os.path.exists(tgz):
        with tarfile.open(tgz) as t:
            t.extractall(os.path.join(root, "brown-samples"), filter="data")
        open(tgz + ".unpacked", "w").close()
        os.remove(tgz)
        print("unpacked Brown Samples", flush=True)
    print(f"== done, {len(errors)} errors", flush=True)
    for e in errors:
        print("  ", e)


main()
