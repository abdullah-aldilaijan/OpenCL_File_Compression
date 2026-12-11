"""ZIP test matrix on real collections: every chunk size on every device set, one collection at a time.

python -I collections_matrix.py <oclzip.exe> <data-root> <out-folder>

Sources: every sub-folder of <data-root> whose name starts with "Collection", each compressed as a whole
folder. Modes: ZIP only (no .ocpk), at every chunk size in MATRIX_CHUNKS, on every device set:
CPU, GPU, iGPU, CPU+iGPU, CPU+GPU, iGPU+GPU and ALL. MATRIX_GPU / MATRIX_IGPU name the discrete and
integrated GPU as `oclzip devices` prints them; leave one empty to leave that GPU out (or if the PC
doesn't have it). With MATRIX_IGPU empty the sets are CPU, GPU and CPU+GPU.

One run per (source, mode). Results go to <out>\\matrix.jsonl, one JSON line per run; finished runs are
skipped on restart. Every archive gets a CRC-32 of the whole file, so the same chunk size can be compared
byte for byte across device sets. CPU ZIPs of sources up to 16 GiB are fully inflated (every member's CRC).
Sources up to 16 GiB are read once before their first run, so no device pays alone for a cold read.

After all oclzip runs, each source is also zipped once with Windows' own "Send to > Compressed (zipped)
folder" (Explorer's zipfldr.dll, driven by winbuiltin.ps1), as a reference ("win-explorer-zip").
Its time is measured inside PowerShell, as in winbuiltin.py. Explorer may write Deflate64, which
Python cannot inflate, so its check is that the archive's entry count matches the source's file count.
MATRIX_WINDOWS_ZIP=0 skips it.
"""
import json, os, re, subprocess, sys, time, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor

CHUNKS = [int(x) for x in os.environ.get("MATRIX_CHUNKS", "1,2,4,8,16,32,64,128,256,512,1024").split(",")]
GPU = os.environ.get("MATRIX_GPU", "NVIDIA")
IGPU = os.environ.get("MATRIX_IGPU", "")
ALL_SETS = [("CPU", "CPU"), ("GPU", GPU), ("iGPU", IGPU), ("CPU_iGPU", f"CPU+{IGPU}"),
            ("CPU_GPU", f"CPU+{GPU}"), ("iGPU_GPU", f"{IGPU}+{GPU}"), ("ALL", "ALL")]
DEVICES = [(l, d) for l, d in ALL_SETS
           if (GPU or "GPU" not in l.replace("iGPU", "")) and (IGPU or "iGPU" not in l)
           # "ALL" means the CPU and every GPU; with the iGPU left out it would still use it, and
           # without it ALL is the same as CPU+GPU, so it only runs when an iGPU is named.
           and (l != "ALL" or (IGPU and GPU))]
FULL_VERIFY_LIMIT = 16 << 30
WIN_PS1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "winbuiltin.ps1")
WINDOWS_ZIP = os.environ.get("MATRIX_WINDOWS_ZIP", "1") != "0"
STALL_SECONDS = int(os.environ.get("MATRIX_WIN_STALL_SECONDS", "180"))


def cpu_seconds(proc):
    """User + kernel CPU seconds of a running process (Windows GetProcessTimes)."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, proc.pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return 0.0
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            return 0.0
        return sum((x.dwHighDateTime << 32 | x.dwLowDateTime) for x in t[2:]) / 1e7
    finally:
        k.CloseHandle(h)


def windows_zip(source, path, src_bytes, src_files, out):
    """One run of Explorer's built-in ZIP on a whole source; returns the result record."""
    target = os.path.join(out, "win.zip")
    if os.path.exists(target):
        os.remove(target)
    t0 = time.perf_counter()
    p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", WIN_PS1,
                          "explorer-zip", path, target], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    # Explorer's ZIP gives up without a word on a file it refuses (and only writes the archive at the
    # end), so a stall shows as a PowerShell process that stops using CPU: stop it after STALL_SECONDS.
    stalled, last_cpu, idle = False, -1.0, 0.0
    while p.poll() is None:
        time.sleep(10)
        cpu = cpu_seconds(p)
        idle = idle + 10 if cpu - last_cpu < 1.0 else 0.0
        last_cpu = cpu
        if idle >= STALL_SECONDS:
            stalled = True
            p.kill()
            break
    out_text = p.communicate()[0] or ""
    wall = time.perf_counter() - t0
    text = out_text + ("\nexplorer-zip stalled: no CPU use for %d s (a file Explorer refuses?)" % STALL_SECONDS
                       if stalled else "")
    p.returncode = p.returncode if not stalled else 1
    m = re.search(r"SECONDS ([\d.]+)", text)
    rec = {"rep": 1, "source": source, "mode": "win-explorer-zip", "device": "Windows Explorer ZIP",
           "chunk_kb": None, "exit": p.returncode, "wall": round(float(m.group(1)) if m else wall, 3),
           "process_seconds": round(wall, 3), "src_bytes": src_bytes, "src_files": src_files,
           "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    if p.returncode == 0 and m and os.path.exists(target):
        rec["bytes"] = os.path.getsize(target)
        rec["saved_pct"] = round(100 * (1 - rec["bytes"] / src_bytes), 3)
        rec["mb_s"] = round(src_bytes / rec["wall"] / 1e6, 1)
        try:
            with zipfile.ZipFile(target) as z:
                entries = sum(1 for i in z.infolist() if not i.is_dir())
                rec["methods"] = sorted({i.compress_type for i in z.infolist() if not i.is_dir()})
            rec["entries"] = entries
            rec["entries_ok"] = entries == src_files
        except Exception as e:
            rec["entries_ok"] = False
            rec["verify_error"] = str(e)
    else:
        rec["error"] = text.strip().splitlines()[-1:] if text.strip() else []
    if os.path.exists(target):
        os.remove(target)
    return rec


# Sub-folders whose name starts with this are sources; "*" = every sub-folder (e.g. SDRBench datasets).
PREFIX = os.environ.get("MATRIX_PREFIX", "collection").lower().replace("*", "")


def sources(root):
    out = []
    for name in sorted(os.listdir(root)):
        p = os.path.join(root, name)
        if os.path.isdir(p) and name.lower().startswith(PREFIX) and not name.startswith(("_", ".")):
            out.append((name, p))
    return out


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


def check_zip(path):
    """Inflates every member; zipfile checks each member's CRC-32 at its end."""
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
    # Each thread opens the archive once (its central directory is read once), then inflates its share.
    parts = [infos[i::8] for i in range(8)]

    def part(items):
        with zipfile.ZipFile(path) as z:
            for info in items:
                with z.open(info) as f:
                    while f.read(16 << 20):
                        pass
        return True

    with ThreadPoolExecutor(8) as pool:
        return all(pool.map(part, parts))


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
    # Only real warnings, not "Packed: <file>" lines whose file name happens to contain "Warning".
    warns = [l.strip() for l in text.splitlines() if "Warning" in l and not l.strip().startswith("Packed:")]
    if warns:
        r["warnings"] = warns
    return r


def main():
    exe, root, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    results = os.path.join(out, "matrix.jsonl")
    done = set()
    if os.path.exists(results):
        for line in open(results, encoding="utf-8"):
            d = json.loads(line)
            done.add((d["source"], d["mode"]))
    srcs = [(s, p, *size_of(p)) for s, p in sources(root)]
    modes = [(f"zip-{label}-{kb}k", dev, kb) for kb in CHUNKS for label, dev in DEVICES]
    total = len(srcs) * (len(modes) + (1 if WINDOWS_ZIP else 0))
    print(f"{len(srcs)} sources x {len(modes)} modes = {total} runs; {len(done)} already done", flush=True)
    print("device sets: " + ", ".join(f"{l}={d}" for l, d in DEVICES), flush=True)
    count = len(done)
    started = time.time()
    run_now = 0
    for source, path, src_bytes, src_files in srcs:
        todo = [m for m in modes if (source, m[0]) not in done]
        if not todo:
            continue
        if src_bytes <= FULL_VERIFY_LIMIT:
            t = time.perf_counter()
            warm(path)
            print(f"warmed {source} in {time.perf_counter() - t:.1f}s", flush=True)
        for mode, dev, kb in todo:
            target = os.path.join(out, "run.zip")
            if os.path.exists(target):
                os.remove(target)
            env = dict(os.environ, OCLZIP_CHUNK_KB=str(kb))
            t0 = time.perf_counter()
            p = subprocess.run([exe, "compress", path, target, "--device", dev], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", env=env)
            wall = time.perf_counter() - t0
            text = p.stdout + p.stderr
            rec = {"rep": 1, "source": source, "mode": mode, "device": dev, "chunk_kb": kb, "exit": p.returncode,
                   "wall": round(wall, 3), "src_bytes": src_bytes, "src_files": src_files,
                   "time": time.strftime("%Y-%m-%d %H:%M:%S")}
            rec.update(parse(text))
            if p.returncode == 0 and os.path.exists(target):
                rec["bytes"] = os.path.getsize(target)
                rec["saved_pct"] = round(100 * (1 - rec["bytes"] / src_bytes), 3)
                rec["mb_s"] = round(src_bytes / wall / 1e6, 1)
                t1 = time.perf_counter()
                rec["archive_crc"] = f"{file_crc(target):08x}"
                if dev == "CPU" and src_bytes <= FULL_VERIFY_LIMIT:
                    try:
                        rec["inflate_ok"] = check_zip(target)
                    except Exception as e:  # a corrupt archive must show up as a failed check
                        rec["inflate_ok"] = False
                        rec["verify_error"] = str(e)
                rec["verify_seconds"] = round(time.perf_counter() - t1, 1)
            else:
                rec["error"] = text.strip().splitlines()[-1:] if text.strip() else []
            if os.path.exists(target):
                os.remove(target)
            with open(results, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            count += 1
            run_now += 1
            ok = rec.get("inflate_ok", "")
            print(f"[{count}/{total}] {source[:13]:13} {mode:18} {wall:8.2f}s {rec.get('mb_s', 0):8.1f} MB/s "
                  f"{rec.get('saved_pct', 0):6.2f}% {rec.get('limited_by', rec.get('error', ''))!s:.40} {ok}",
                  flush=True)
    # Windows' own ZIP once per source, after every oclzip run, so it never overlaps them.
    if WINDOWS_ZIP:
        for source, path, src_bytes, src_files in srcs:
            if (source, "win-explorer-zip") in done:
                continue
            rec = windows_zip(source, path, src_bytes, src_files, out)
            with open(results, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            count += 1
            run_now += 1
            print(f"[{count}/{total}] {source[:13]:13} {'win-explorer-zip':18} {rec['wall']:8.2f}s "
                  f"{rec.get('mb_s', 0):8.1f} MB/s {rec.get('saved_pct', 0):6.2f}% "
                  f"entries ok: {rec.get('entries_ok', rec.get('error', ''))}", flush=True)
    print(f"finished: {count}/{total} runs, {run_now} in this session, {(time.time() - started) / 3600:.2f} h",
          flush=True)


main()
