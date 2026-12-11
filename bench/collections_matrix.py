"""ZIP test matrix on real collections (one folder per collection), plus Windows' own ZIP for reference.

python -I -u collections_matrix.py <oclzip.exe> <EXPERIMENT-folder> <out-folder>

Sources: every sub-folder of <EXPERIMENT-folder>, each compressed as one whole folder.
Options: ZIP (`oclzip compress`) at chunk sizes 1 KiB to 1 MiB (OCLZIP_CHUNK_KB) on 3 device sets:
CPU, GPU (MATRIX_GPU, the discrete GPU's name as `oclzip devices` prints it) and CPU+GPU. With
MATRIX_IGPU set (part of the integrated GPU's name), iGPU, CPU+iGPU, iGPU+GPU and ALL are added;
leave it empty to keep the iGPU out. One run per cell (rep 1).

After every oclzip run, each collection is zipped once more with Explorer's "Send to > Compressed
(zipped) folder" (winbuiltin.ps1 explorer-zip, timed inside PowerShell); MATRIX_WINDOWS_ZIP=0 skips it.

Verification: every ZIP gets a CRC-32 of the whole archive, so ZIPs at one chunk size can be compared
byte for byte across device sets; CPU ZIPs of collections up to 16 GiB are fully inflated (every
member's CRC). The Windows ZIPs are opened and must list one entry per source file (Explorer may use
Deflate64, which Python cannot inflate).

Rules (TEST_MATRIX.md): one compression at a time, archives written to <out-folder> and deleted after
each run. Results: <out-folder>/matrix.jsonl; finished runs are skipped, so run the same command again
to continue. Failed runs are moved to <out-folder>/failed.jsonl on restart and run again.
The PC is kept awake while this runs.
"""
import ctypes, json, os, re, shutil, statistics, subprocess, sys, time, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor

CHUNKS = [int(x) for x in os.environ.get("MATRIX_CHUNKS", "1,2,4,8,16,32,64,128,256,512,1024").split(",")]
GPU = os.environ.get("MATRIX_GPU", "NVIDIA")
IGPU = os.environ.get("MATRIX_IGPU", "")
DEVICES = [("CPU", "CPU"), ("GPU", GPU), ("CPU_GPU", f"CPU+{GPU}")]
if IGPU:
    DEVICES += [("iGPU", IGPU), ("CPU_iGPU", f"CPU+{IGPU}"), ("iGPU_GPU", f"{IGPU}+{GPU}"), ("ALL", "ALL")]
WINDOWS_ZIP = os.environ.get("MATRIX_WINDOWS_ZIP", "1") != "0"
FULL_CHECK = 16 << 30
IDLE_LIMIT = 180
PS1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "winbuiltin.ps1")


def keep_awake():
    try:  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: no sleep while this process runs (the screen may still lock)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass


def collections(root):
    return [(n, os.path.join(root, n)) for n in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, n))]


def size_of(path):
    total = files = 0
    for d, _, names in os.walk(path):
        for n in names:
            total += os.path.getsize(os.path.join(d, n))
            files += 1
    return total, files


def warm(path):
    buf = bytearray(16 << 20)
    for d, _, ns in os.walk(path):
        for n in ns:
            with open(os.path.join(d, n), "rb", buffering=0) as h:
                while h.readinto(buf):
                    pass


def file_crc(path):
    crc, buf = 0, bytearray(16 << 20)
    view = memoryview(buf)
    with open(path, "rb", buffering=0) as f:
        while True:
            n = f.readinto(buf)
            if not n:
                return f"{crc:08x}"
            crc = zlib.crc32(view[:n], crc)


def check_zip(path):
    """Inflates every member; zipfile checks each member's CRC at its end."""
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]

    def part(names):  # one open archive per worker: re-reading the central directory per member is slow on many files
        with zipfile.ZipFile(path) as z:
            for name in names:
                with z.open(name) as f:
                    while f.read(16 << 20):
                        pass
        return True

    workers = 8
    with ThreadPoolExecutor(workers) as pool:
        return all(pool.map(part, [names[i::workers] for i in range(workers)]))


def cpu_seconds(handle):
    """User + kernel CPU time of a process (Windows), from its handle."""
    k, u, c, e = (ctypes.c_ulonglong() for _ in range(4))
    ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(handle)), ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    return (k.value + u.value) / 1e7


def run_explorer_zip(path, target, temp):
    """Explorer's ZIP, with TEMP/TMP on the data drive (it builds the ZIP there first). If PowerShell uses no
    CPU for IDLE_LIMIT seconds (Explorer's error popup waits forever), it is stopped and the run fails."""
    os.makedirs(temp, exist_ok=True)
    env = dict(os.environ, TEMP=temp, TMP=temp)
    p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS1, "explorer-zip", path, target],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env)
    out, last_cpu, last_change, stalled = [], -1.0, time.time(), False
    import threading
    reader = threading.Thread(target=lambda: out.extend(p.stdout), daemon=True)
    reader.start()
    while p.poll() is None:
        time.sleep(10)
        cpu = cpu_seconds(p._handle)
        if cpu - last_cpu > 0.5:
            last_cpu, last_change = cpu, time.time()
        elif time.time() - last_change > IDLE_LIMIT:
            stalled = True
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            break
    p.wait()
    reader.join(5)
    return p.returncode if not stalled else -5, "".join(out) + (f"\nError: no CPU use for {IDLE_LIMIT} s, stopped" if stalled else "")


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


def modes():
    return [(f"zip-{label}-{kb}k", dev, kb) for kb in CHUNKS for label, dev in DEVICES]


def load(results, failed):
    rows = [json.loads(l) for l in open(results, encoding="utf-8")] if os.path.exists(results) else []
    ok = [r for r in rows if r["exit"] == 0]
    bad = [r for r in rows if r["exit"] != 0]
    if bad:  # keep a record of every failure, and run those cells again
        with open(failed, "a", encoding="utf-8") as f:
            for r in bad:
                f.write(json.dumps(r) + "\n")
        with open(results, "w", encoding="utf-8") as f:
            for r in ok:
                f.write(json.dumps(r) + "\n")
    return {(r["source"], r["mode"]) for r in ok}


def main():
    exe, root, out = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    keep_awake()
    results, failed = os.path.join(out, "matrix.jsonl"), os.path.join(out, "failed.jsonl")
    done = load(results, failed)
    srcs = [(n, p, *size_of(p)) for n, p in collections(root)]
    plan = [(s, m) for s in srcs for m in modes()] + ([(s, ("windows-explorer-zip", None, None)) for s in srcs] if WINDOWS_ZIP else [])
    todo = [(s, m) for s, m in plan if (s[0], m[0]) not in done]
    total, start_done = len(plan), len(plan) - len(todo)
    print(f"{total} runs planned, {start_done} done, {len(todo)} to go; device sets: {', '.join(d for _, d in DEVICES)}", flush=True)
    t_start, bytes_done, n_done = time.time(), 0, 0
    warmed = set()

    def write(rec, idx):
        with open(results, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        left = sum(s[2] for s, _ in todo[idx + 1:])
        rate = bytes_done / max(1e-9, time.time() - t_start)
        eta = left / rate if rate else 0
        print(f"[{start_done + idx + 1}/{total}] {rec['source'][:24]:24} {rec['mode']:22} {rec['wall']:8.1f}s "
              f"{rec.get('mb_s', 0):7.0f} MB/s {rec.get('saved_pct', 0):6.2f}% "
              f"{'ok' if rec['exit'] == 0 else 'FAILED ' + str(rec.get('error'))} "
              f"| est. {eta / 3600:.1f} h left", flush=True)

    for idx, ((name, path, src_bytes, src_files), (mode, dev, kb)) in enumerate(todo):
        windows = mode.startswith("windows-")
        if src_bytes < FULL_CHECK and name not in warmed and not windows:
            warm(path)  # sources that fit in memory: no run is the only one to read them cold
            warmed.add(name)
        target = os.path.join(out, "w_run.zip")
        if os.path.exists(target):
            os.remove(target)
        rec = {"rep": 1, "source": name, "mode": mode, "src_bytes": src_bytes, "src_files": src_files}
        t0 = time.perf_counter()
        if windows:
            temp = os.path.join(out, "wintemp")
            code, text = run_explorer_zip(path, target, temp)
            shutil.rmtree(temp, ignore_errors=True)
            wall = time.perf_counter() - t0
            s = re.search(r"SECONDS ([\d.]+)", text)
            rec.update(exit=code, wall=round(float(s.group(1)) if s else wall, 3), process_wall=round(wall, 3), device_set="Windows")
        else:
            env = dict(os.environ, OCLZIP_CHUNK_KB=str(kb))
            p = subprocess.run([exe, "compress", path, target, "--device", dev], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env)
            wall = time.perf_counter() - t0
            text = p.stdout + p.stderr
            rec.update(exit=p.returncode, wall=round(wall, 3), chunk_kib=kb, device=dev)
            rec.update(parse(text))
        rec["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if rec["exit"] == 0 and os.path.exists(target):
            rec["bytes"] = os.path.getsize(target)
            rec["saved_pct"] = round(100 * (1 - rec["bytes"] / src_bytes), 3)
            rec["mb_s"] = round(src_bytes / rec["wall"] / 1e6, 1)
            t1 = time.perf_counter()
            rec["archive_crc"] = file_crc(target)
            try:
                with zipfile.ZipFile(target) as z:  # every ZIP: one entry per source file
                    entries = [i for i in z.infolist() if not i.is_dir()]
                rec["entries"] = len(entries)
                rec["methods"] = sorted({i.compress_type for i in entries})
                rec["entries_ok"] = len(entries) == src_files
                if not rec["entries_ok"]:
                    rec["exit"], rec["error"] = -3, [f"{len(entries)} entries for {src_files} files"]
                elif not windows and dev == "CPU" and src_bytes <= FULL_CHECK:
                    rec["inflate_ok"] = check_zip(target)
            except Exception as e:
                rec["exit"], rec["error"] = -4, [f"check failed: {str(e)[:200]}"]
            rec["verify_seconds"] = round(time.perf_counter() - t1, 1)
        else:
            if rec["exit"] == 0:
                rec["exit"] = -2
            lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
            rec["error"] = ([l for l in lines if "xception" in l or "rror" in l or "ail" in l] or lines[-2:])[:4]
        if os.path.exists(target):
            os.remove(target)
        bytes_done += src_bytes
        write(rec, idx)
    print(f"== done {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)


main()
