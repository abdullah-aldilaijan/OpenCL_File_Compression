"""Fills in files still missing from the Hugging Face layout by streaming the SDRBench Globus
tar.gz archives (no archive is stored on disk). A member is written only if a missing Hugging Face
file of the same folder and name exists; it is written to "<name>.part" and renamed only when its
size and SHA-256 match the Hugging Face listing. Nothing downloaded is executed.

python -I -u sdrbench_globus_fill.py <dest-root> <hf_list.json> [workers]
hf_list.json: [{"ds", "path", "size", "sha"}...] from the Hugging Face tree listing.
"""
import hashlib, json, os, sys, tarfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

B = "https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/"
JOBS = [("hacc", f"multi-timesteps/{n}", f"EXASKY/HACC/multi-timesteps/{n}.tar.gz")
        for n in ("1840", "20000", "24120", "30210", "4529")]
JOBS += [("hurricane-isabel", f, f"Hurricane-ISABEL/SDRBENCH-Hurricane-ISABEL-{f}.tar.gz")
         for f in ("QGRAUP_log10", "QICE_log10", "QICEf", "QRAIN_log10", "QRAINf", "QSNOW_log10",
                   "QSNOWf", "QVAPORf", "TCf", "Uf", "Vf", "Wf")]


def job(root, want, ds, folder, url):
    need = {}
    for f in want:
        if f["ds"] == ds and f["path"].rsplit("/", 1)[0] == folder:
            dest = os.path.join(root, ds, *f["path"].split("/"))
            if not (os.path.exists(dest) and os.path.getsize(dest) == f["size"]):
                need[f["path"].rsplit("/", 1)[1]] = (dest, f["size"], f["sha"])
    if not need:
        return ds, folder, 0, 0, []
    got, n, errs = 0, 0, []
    for attempt in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(B + url, headers={"User-Agent": "bench-client"}), timeout=300)
            with tarfile.open(fileobj=r, mode="r|gz") as t:
                for m in t:
                    name = m.name.rsplit("/", 1)[-1]
                    if not m.isfile() or name not in need:
                        continue
                    dest, size, sha = need[name]
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    src, h, w = t.extractfile(m), hashlib.sha256(), 0
                    with open(dest + ".part", "wb") as o:
                        while True:
                            b = src.read(8 << 20)
                            if not b:
                                break
                            o.write(b); h.update(b); w += len(b)
                    if w != size or (sha and h.hexdigest() != sha):
                        errs.append(f"{ds}/{folder}/{name}: size {w}/{size} or sha256 mismatch")
                        os.remove(dest + ".part")
                        continue
                    os.replace(dest + ".part", dest)
                    del need[name]
                    got += w; n += 1
            break
        except Exception as e:
            errs.append(f"{ds}/{folder} attempt {attempt + 1}: {type(e).__name__}: {e}")
            time.sleep(15 * (attempt + 1))
    errs += [f"{ds}/{folder}/{k}: not in archive or failed" for k in need]
    return ds, folder, n, got, errs


def main():
    root = os.path.normpath(sys.argv[1])
    want = json.load(open(sys.argv[2]))
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    t0, total, errors = time.time(), 0, []
    with ThreadPoolExecutor(workers) as pool:
        futs = [pool.submit(job, root, want, *j) for j in JOBS]
        for fu in as_completed(futs):
            ds, folder, n, got, errs = fu.result()
            total += got
            errors += errs
            print(f"{ds}/{folder}: {n} files, {got / 1e9:.1f} GB; {total / 1e9:.1f} GB in all, "
                  f"{total / 1e6 / max(time.time() - t0, 1):.0f} MB/s, {time.strftime('%H:%M:%S')}", flush=True)
            for e in errs:
                print("  ", e, flush=True)
    print(f"== done, {len(errors)} problems", flush=True)


main()
