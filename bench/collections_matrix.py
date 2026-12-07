"""ZIP test matrix on real folders ("collections"), plus Windows' own ZIP for reference.

python -I -u collections_matrix.py <oclzip.exe> <EXPERIMENT-folder> <out-folder>

Sources: every sub-folder of <EXPERIMENT-folder>, each compressed as a whole folder.
Modes: ZIP (oclzip compress) at every chunk size (1 KiB .. 1 MiB) on every device set this PC has:
  CPU, GPU (MATRIX_GPU), iGPU (MATRIX_IGPU), CPU+iGPU, CPU+GPU, iGPU+GPU and ALL (CPU+GPU+iGPU).
  A set that needs a missing GPU is left out; with only one GPU, ALL would be the same as CPU+GPU
  and is left out too.
Then, after every oclzip run (MATRIX_WINDOWS_ZIP=0 skips it), each collection once with Explorer's
"Send to > Compressed (zipped) folder", scripted by winbuiltin.ps1.

One run at a time. Each archive is written to <out-folder>, checked and deleted. Results are one
JSON line per run in <out-folder>\\matrix.jsonl; finished (source, mode) runs are skipped on restart.

Checks: a CRC-32 of every archive file (ZIPs of one chunk size must be byte-identical across device
sets), the number of file entries in every ZIP (must equal the source's file count), and the CPU
ZIP of every collection up to 16 GiB fully inflated with zipfile (every member's CRC checked).
"""
import json, os, re, subprocess, sys, time, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CHUNKS = [int(x) for x in os.environ.get("MATRIX_CHUNKS", "1,2,4,8,16,32,64,128,256,512,1024").split(",")]
GPU = os.environ.get("MATRIX_GPU", "")
IGPU = os.environ.get("MATRIX_IGPU", "")
WINDOWS_ZIP = os.environ.get("MATRIX_WINDOWS_ZIP", "1") != "0"
FULL_LIMIT = 16 << 30


def device_sets():
    out = [("CPU", "CPU")]
    if GPU:
        out.append(("GPU", GPU))
    if IGPU:
        out.append(("iGPU", IGPU))
        out.append(("CPU_iGPU", f"CPU+{IGPU}"))
    if GPU:
        out.append(("CPU_GPU", f"CPU+{GPU}"))
    if GPU and IGPU:
        out.append(("iGPU_GPU", f"{IGPU}+{GPU}"))
        out.append(("ALL", f"CPU+{IGPU}+{GPU}"))
    return out


def sources(root):
    return [(n, os.path.join(root, n)) for n in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, n))]


def size_of(path):
    total = files = 0
    for d, _, names in os.walk(path):
        for n in names:
            total += os.path.getsize(os.path.join(d, n))
            files += 1
    return total, files


def file_crc(path):
    crc = 0
    buf = bytearray(16 << 20)
    view = memoryview(buf)
    with open(path, "rb", buffering=0) as f:
        while True:
            n = f.readinto(buf)
            if not n:
                return crc
            crc = zlib.crc32(view[:n], crc)


def warm(path):
    buf = bytearray(16 << 20)
    for d, _, ns in os.walk(path):
        for n in ns:
            with open(os.path.join(d, n), "rb", buffering=0) as h:
                while h.readinto(buf):
                    pass


def zip_entries(path):
    with zipfile.ZipFile(path) as z:
        return sum(1 for i in z.infolist() if not i.is_dir())


def check_zip(path, threads=8):
    """Inflates every member; zipfile checks each member's CRC at its end. Each thread opens the
    archive once (reopening it per member would re-read the whole central directory every time)."""
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]

    def part(k):
        with zipfile.ZipFile(path) as z:
            for name in names[k::threads]:
                with z.open(name) as f:
                    while f.read(16 << 20):
                        pass
        return True

    with ThreadPoolExecutor(threads) as pool:
        return all(pool.map(part, range(threads)))


def explorer_refused(path):
    """Explorer's ZIP refuses names with characters outside the OEM code page (e.g. "…", Chinese)
    and shows a dialog even with "no error UI", which would block the run. Returns such names."""
    import ctypes
    cp = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    bad = []
    for d, ds, fs in os.walk(path):
        for n in ds + fs:
            try:
                n.encode(cp)
            except UnicodeEncodeError:
                bad.append(n)
    return bad


def parse(text):
    r = {}
    m = re.search(r"Total elapsed: ([\d.]+)s", text)
    if m:
        r["tool_seconds"] = float(m.group(1))
    m = re.search(r"Limited by: (.*)", text)
    if m:
        r["limited_by"] = m.group(1).strip()
    shares = re.findall(r"^\s+(.+?)\s{2,}(\d+) batches,\s+([\d.]+)% of chunks", text, re.M)
    if shares:
        r["split"] = {name.strip(): float(p) for name, _, p in shares}
    return r


def main():
    # Absolute paths with backslashes: Explorer's Shell.NameSpace() returns nothing for "C:/..." paths.
    exe, root, out = (os.path.normpath(os.path.abspath(a)) for a in sys.argv[1:4])
    os.makedirs(out, exist_ok=True)
    results = os.path.join(out, "matrix.jsonl")
    done = set()
    if os.path.exists(results):
        for line in open(results, encoding="utf-8"):
            d = json.loads(line)
            done.add((d["source"], d["mode"]))
    srcs = [(n, p) + size_of(p) for n, p in sources(root)]
    devs = device_sets()
    plan = [(n, p, b, f, f"zip-{label}-{kb}k", dev, kb) for n, p, b, f in srcs for kb in CHUNKS for label, dev in devs]
    if WINDOWS_ZIP:
        plan += [(n, p, b, f, "win-explorer-zip", None, None) for n, p, b, f in srcs]
    total = len(plan)
    count = sum(1 for x in plan if (x[0], x[4]) in done)
    print(f"device sets: {', '.join(l + '=' + d for l, d in devs)}; {total} runs, {count} already done", flush=True)
    warmed = set()
    for source, path, src_bytes, src_files, mode, dev, kb in plan:
        if (source, mode) in done:
            continue
        # Collections that fit in the file cache are read once first, so the first run is not the
        # only one paying for a cold read. Larger ones are read from the drive by every run.
        if source not in warmed and src_bytes <= FULL_LIMIT:
            warm(path)
        warmed.add(source)
        target = os.path.join(out, "run_tmp.zip")
        if os.path.exists(target):
            os.remove(target)
        rec = {"source": source, "mode": mode, "src_bytes": src_bytes, "src_files": src_files,
               "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        if dev is not None:
            rec.update(device=dev, chunk_kb=kb)
            cmd = [exe, "compress", path, target, "--device", dev]
            env = dict(os.environ, OCLZIP_CHUNK_KB=str(kb))
        else:
            rec.update(device="Windows Explorer", chunk_kb=None)
            bad = explorer_refused(path)
            if bad:
                rec.update(exit=None, refused=len(bad), error=[
                    f"Explorer refuses {len(bad)} file names with characters outside the OEM code page, "
                    f"e.g. {bad[0]!r}; not run"])
                with open(results, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec) + "\n")
                count += 1
                print(f"[{count}/{total}] {source[:24]:24} {mode:22} refused: {len(bad)} names", flush=True)
                continue
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   os.path.join(HERE, "explorer_zip.ps1"), path, target, "12"]
            # Explorer builds the whole ZIP in %TEMP% before moving it to the target: keep that on
            # the output drive (C: is too small for a 60-100 GB ZIP).
            tmp = os.path.join(out, "explorer_tmp")
            os.makedirs(tmp, exist_ok=True)
            env = dict(os.environ, TEMP=tmp, TMP=tmp)
        t0 = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        wall = time.perf_counter() - t0
        text = p.stdout + p.stderr
        rec.update(exit=p.returncode, wall=round(wall, 3))
        if dev is None:
            m = re.search(r"SECONDS ([\d.]+)", text)
            if m:
                wall = float(m.group(1))  # time inside PowerShell, without its start-up
                rec["seconds_inside"] = wall
        rec.update(parse(text))
        if p.returncode == 0 and os.path.exists(target):
            rec["seconds"] = round(wall, 3)
            rec["bytes"] = os.path.getsize(target)
            rec["saved_pct"] = round(100 * (1 - rec["bytes"] / src_bytes), 3)
            rec["mb_s"] = round(src_bytes / wall / 1e6, 1)
            t1 = time.perf_counter()
            rec["archive_crc"] = f"{file_crc(target):08x}"
            try:
                rec["entries"] = zip_entries(target)
                rec["entries_ok"] = rec["entries"] == src_files
            except Exception as e:
                rec["entries_ok"] = False
                rec["error"] = [f"zip does not open: {e}"]
            if dev == "CPU" and src_bytes <= FULL_LIMIT and rec.get("entries_ok"):
                try:
                    rec["inflate_ok"] = check_zip(target)
                except Exception as e:
                    rec["inflate_ok"] = False
                    rec["error"] = [f"inflate: {e}"]
            rec["verify_seconds"] = round(time.perf_counter() - t1, 1)
        else:
            rec["error"] = text.strip().splitlines()[-3:] if text.strip() else []
        if os.path.exists(target):
            os.remove(target)
        if dev is None:
            import shutil
            shutil.rmtree(os.path.join(out, "explorer_tmp"), ignore_errors=True)
        with open(results, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        count += 1
        ok = rec.get("inflate_ok", rec.get("entries_ok", ""))
        print(f"[{count}/{total}] {source[:24]:24} {mode:22} {wall:8.2f}s {rec.get('mb_s', 0):8.1f} MB/s "
              f"{rec.get('saved_pct', 0):6.2f}% {rec.get('limited_by', '')[:28]:28} {ok}", flush=True)
    print("== all runs done", flush=True)


main()
