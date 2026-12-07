"""oclzip against the compressors built into Windows, on the same sources as matrix.py.

python -I winbuiltin.py <oclzip.exe> <sizes-folder> <rep> [--only SUBSTR]

Methods (all ship with Windows 11; nothing to install):
  explorer-zip                 Explorer "Send to > Compressed (zipped) folder" (zipfldr.dll), scripted
  ps-compress-archive[-fastest] PowerShell 5.1 Compress-Archive, Optimal (default) / Fastest
  dotnet-zip-optimal/-fastest  .NET System.IO.Compression.ZipFile, the library behind Compress-Archive
  tar-zip / tar-gz / tar-zst / tar-7z  C:\\Windows\\System32\\tar.exe (bsdtar / libarchive), default levels
  compact-LZNT1 / -XPRESS4K / -XPRESS8K / -XPRESS16K / -LZX  NTFS compression (compact.exe), on a copy
and, for comparison on the same day, oclzip: ZIP on the CPU at 32 KiB (default) and 8 KiB chunks,
.ocpk fast (XPRESS, 4 MiB blocks, default) and .ocpk max (LZMS, 16 MiB blocks).

Speed is source bytes / seconds. For the PowerShell and Explorer methods the seconds are measured
inside PowerShell, so PowerShell's own start-up is not counted. compact.exe compresses files in
place, so each source is copied first (not timed) and every algorithm is undone after its run.
tar-7z is about 5 MB/s, so it runs in rep 1 only. Rep 1 also checks every archive: ZIPs are fully
inflated (CRC of every member), tar formats are fully decoded with tar.exe, .ocpk with oclzip test
(sources over 16 GiB are not checked). Results: <OCLZIP_BENCH_OUT>\\winbuiltin.jsonl; finished
(rep, source, mode) runs are skipped on restart.
"""
import json, os, re, shutil, subprocess, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor

SETS = ["s010M", "s050M", "s100M", "s500M", "s001G", "s010G"]


def sources(root):  # the 13 standard sources of matrix.py
    out = []
    for s in SETS:
        out.append((f"{s}/one", os.path.join(root, s, "f01.bin")))
        out.append((f"{s}/all", os.path.join(root, s)))
    out.append(("everything", root))
    return out


def size_of(path):
    if os.path.isfile(path):
        return os.path.getsize(path), 1
    total = files = 0
    for d, _, names in os.walk(path):
        for n in names:
            total += os.path.getsize(os.path.join(d, n))
            files += 1
    return total, files


def warm(path):
    files = [path] if os.path.isfile(path) else [os.path.join(d, n) for d, _, ns in os.walk(path) for n in ns]
    buf = bytearray(16 << 20)
    for f in files:
        with open(f, "rb", buffering=0) as h:
            while h.readinto(buf):
                pass


def check_zip(path):
    """Inflates every member; zipfile checks each member's CRC at its end."""
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]

    def one(name):
        with zipfile.ZipFile(path) as z, z.open(name) as f:
            while f.read(16 << 20):
                pass
        return True

    with ThreadPoolExecutor(8) as pool:
        return all(pool.map(one, names))

OUT = os.environ.get("OCLZIP_BENCH_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench_out"))
RESULTS = os.path.join(OUT, "winbuiltin.jsonl")
TMP = os.path.join(OUT, "wb_tmp")
PS1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "winbuiltin.ps1")
TAR = r"C:\Windows\System32\tar.exe"
COMPACT = r"C:\Windows\System32\compact.exe"
TIMEOUT = 4 * 3600
REP1_ONLY = {"tar-7z"}
FULL_CHECK = 16 << 30

PS_METHODS = ["explorer-zip", "ps-compress-archive", "ps-compress-archive-fastest", "dotnet-zip-optimal", "dotnet-zip-fastest"]
TAR_METHODS = [("tar-zip", ".zip"), ("tar-gz", ".tar.gz"), ("tar-zst", ".tar.zst"), ("tar-7z", ".7z")]
COMPACT_ALGS = ["LZNT1", "XPRESS4K", "XPRESS8K", "XPRESS16K", "LZX"]
OCLZIP = [("oclzip-zip-CPU-32k", "zip", {"OCLZIP_CHUNK_KB": "32"}),
          ("oclzip-zip-CPU-8k", "zip", {"OCLZIP_CHUNK_KB": "8"}),
          ("oclzip-ocpk-fast-4m", "fast", {"OCLZIP_PACK_BLOCK_MB": "4"}),
          ("oclzip-ocpk-max-16m", "max", {"OCLZIP_PACK_BLOCK_MB": "16"})]


def run(cmd, env=None, cwd=None):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=cwd, timeout=TIMEOUT)
        code, text = p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        code, text = -1, f"timed out after {TIMEOUT} s"
    return code, text, time.perf_counter() - t0


def archive_methods():
    """(mode, ext, fn(src, target) -> (exit, text, wall, seconds))"""
    out = []
    for m in PS_METHODS:
        def f(src, target, m=m):
            code, text, wall = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS1, m, src, target])
            s = re.search(r"SECONDS ([\d.]+)", text)
            return code, text, wall, float(s.group(1)) if s and code == 0 else wall
        out.append((m, ".zip", f))
    for m, ext in TAR_METHODS:
        def f(src, target):
            parent, name = os.path.split(os.path.normpath(src))
            code, text, wall = run([TAR, "-a", "-c", "-f", target, "-C", parent, name])
            return code, text, wall, wall
        out.append((m, ext, f))
    for m, kind, env_extra in OCLZIP:
        def f(src, target, kind=kind, env_extra=env_extra):
            cmd = [EXE, "compress", src, target, "--device", "CPU"] if kind == "zip" else [EXE, "pack", src, target, "--level", kind]
            code, text, wall = run(cmd, env=dict(os.environ, **env_extra))
            return code, text, wall, wall
        out.append((m, ".zip" if kind == "zip" else ".ocpk", f))
    return out


def same_bytes(a, b):
    with open(a, "rb", buffering=0) as x, open(b, "rb", buffering=0) as y:
        while True:
            p, q = x.read(16 << 20), y.read(16 << 20)
            if p != q:
                return False
            if not p:
                return True


def check_by_explorer(src, target):
    """Explorer writes Deflate64 (method 9) for large files, which zipfile cannot read: extract with
    Explorer and compare every file with the source byte for byte."""
    out = os.path.join(TMP, "x")
    shutil.rmtree(out, ignore_errors=True)
    code, _, _ = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS1, "explorer-unzip", target, out])
    try:
        if code != 0:
            return False
        base = os.path.join(out, os.path.basename(os.path.normpath(src)))
        if os.path.isfile(src):
            return same_bytes(src, base)
        pairs = [(os.path.join(d, n), os.path.join(base, os.path.relpath(os.path.join(d, n), src)))
                 for d, _, ns in os.walk(src) for n in ns]
        return all(os.path.exists(b) and same_bytes(a, b) for a, b in pairs)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def verify(mode, target, src):
    if target.endswith(".zip"):
        try:
            return check_zip(target)
        except NotImplementedError:
            return check_by_explorer(src, target)
    if target.endswith(".ocpk"):
        code, text, _ = run([EXE, "test", target])
        return code == 0 and "PASS" in text
    code, _, _ = run([TAR, "-x", "-O", "-f", target], cwd=TMP)  # decodes everything, output discarded
    return code == 0


def write(rec):
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"{rec['source']:12} {rec['mode']:28} {rec.get('seconds', rec['wall']):8.2f}s {rec.get('mb_s', 0):8.1f} MB/s "
          f"{rec.get('saved_pct', 0):6.2f}% {rec.get('verify_ok', '')} {'' if rec['exit'] == 0 else rec.get('error')}", flush=True)


def compact_source(rep, source, path, src_bytes, src_files, done):
    todo = [a for a in COMPACT_ALGS if (rep, source, f"compact-{a}") not in done]
    if not todo:
        return
    copy = os.path.join(TMP, "c")
    shutil.rmtree(copy, ignore_errors=True)
    os.makedirs(copy)
    if os.path.isfile(path):
        shutil.copyfile(path, os.path.join(copy, os.path.basename(path)))
    else:
        shutil.copytree(path, os.path.join(copy, os.path.basename(os.path.normpath(path))))
    for a in todo:
        args = ["/C"] if a == "LZNT1" else ["/C", f"/EXE:{a}"]
        code, text, wall = run([COMPACT, *args, f"/S:{copy}", "/I", "/Q"])
        rec = {"rep": rep, "source": source, "mode": f"compact-{a}", "exit": code, "wall": round(wall, 3),
               "seconds": round(wall, 3), "src_bytes": src_bytes, "src_files": src_files, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        m = re.search(r"([\d,]+) total bytes of data are stored in ([\d,]+) bytes", text)
        if code == 0 and m:
            stored = int(m.group(2).replace(",", ""))
            rec.update(bytes=stored, saved_pct=round(100 * (1 - stored / src_bytes), 3), mb_s=round(src_bytes / wall / 1e6, 1))
        else:
            rec["error"] = text.strip().splitlines()[-1:]
        write(rec)
        run([COMPACT, "/U", *([] if a == "LZNT1" else ["/EXE"]), f"/S:{copy}", "/I", "/Q"])  # undo, not timed
    shutil.rmtree(copy, ignore_errors=True)


def main():
    global EXE
    EXE, root, rep = sys.argv[1], sys.argv[2], int(sys.argv[3])
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    os.makedirs(TMP, exist_ok=True)
    done = set()
    if os.path.exists(RESULTS):
        for line in open(RESULTS, encoding="utf-8"):
            d = json.loads(line)
            if d["exit"] == 0:
                done.add((d["rep"], d["source"], d["mode"]))
    methods = [m for m in archive_methods() if rep == 1 or m[0] not in REP1_ONLY]
    for source, path in sources(root):
        if only and only not in source:
            continue
        src_bytes, src_files = size_of(path)
        order = methods
        if rep >= 2:  # same rule as matrix.py: rotate the start, and warm sources that fit in the cache
            shift = (rep * 5) % len(order)
            order = order[shift:] + order[:shift]
            if src_bytes < (16 << 30) and any((rep, source, m[0]) not in done for m in order):
                warm(path)
        for mode, ext, fn in order:
            if (rep, source, mode) in done:
                continue
            target = os.path.join(TMP, "w_run" + ext)
            if os.path.exists(target):
                os.remove(target)
            code, text, wall, seconds = fn(path, target)
            rec = {"rep": rep, "source": source, "mode": mode, "exit": code, "wall": round(wall, 3), "seconds": round(seconds, 3),
                   "src_bytes": src_bytes, "src_files": src_files, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
            if code == 0 and os.path.exists(target):
                rec["bytes"] = os.path.getsize(target)
                rec["saved_pct"] = round(100 * (1 - rec["bytes"] / src_bytes), 3)
                rec["mb_s"] = round(src_bytes / seconds / 1e6, 1)
                if rep == 1 and src_bytes <= FULL_CHECK:
                    t1 = time.perf_counter()
                    try:
                        rec["verify_ok"] = bool(verify(mode, target, path))
                    except Exception as e:
                        rec["verify_ok"] = False
                        rec["verify_error"] = str(e)[:200]
                    rec["verify_seconds"] = round(time.perf_counter() - t1, 1)
            else:
                if code == 0:
                    rec["exit"] = -2
                lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
                rec["error"] = ([l for l in lines if "xception" in l or "rror" in l] or lines)[:4]
            if os.path.exists(target):
                os.remove(target)
            write(rec)
        compact_source(rep, source, path, src_bytes, src_files, done)


main()
