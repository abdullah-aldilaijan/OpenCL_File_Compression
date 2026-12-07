I want you to benchmark the oclzip program (OpenCL file compression) on this PC with the SDRBench scientific datasets, and make a report like the project's bench/report.html, plus a CSV.

The code

* Use the oclzip code from my USB drive: the folder `OpenCL_File_Compression` (it is the `feat/device-combos` version, with uncommitted changes; do NOT download it from GitHub, that version lacks the `+` device combinations and the iGPU corrupt-ZIP fix).
* Copy it to a local working folder and don't change anything on the USB drive.
* Build it with `build.cmd` (needs Visual Studio 2022 Build Tools with the C++ workload). If they're missing, install them with winget: `winget install --id Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"`. If the build fails on `std::unique_ptr`, add `#include <memory>` to src/common.h.
* The scripts need Python 3. If it's missing, install it with winget (`Python.Python.3.13`).
* Run `build\oclzip.exe devices` to get the exact device names. Use the discrete GPU's name exactly as listed. Ignore the integrated GPU (iGPU) completely, even if the PC has one: it is not part of this test.

The data: SDRBench (https://sdrbench.github.io/datasets.html)

* All 15 datasets, about 552 GB in 3,001 files. Pick ONE fast internal drive (NVMe/SSD) with at least 850 GB free for the data plus the test archives (the largest dataset, HACC, makes a ZIP of about 150 GB). If no drive has that much room, stop and tell me.
* If my WD Elements external drive (label "Elements") has an `SDRBench` folder, copy it from there instead of downloading, and check the copy (same file count, names and sizes per dataset). Never change anything on the external drive.
* Otherwise download, into `<drive>\SDRBench\data\<dataset>\`:
   * The 13 datasets mirrored on Hugging Face (already unpacked, no archives): exaalt, basilisk-turbulence, cesm-atm, hacc, exafel, nyx, hurricane-isabel, miranda, nwchem, qmcpack, s3d, xgc, scale-letkf. List each with `https://huggingface.co/api/datasets/sdrbench/<name>/tree/main?recursive=true` (follow the `Link: rel="next"` header for more pages), skip `.gitattributes`, and download each file from `https://huggingface.co/datasets/sdrbench/<name>/resolve/main/<path>`, keeping its path. Check every large file's SHA-256 against the `lfs.oid` in the listing and its size against `lfs.size`.
   * NSTX GPI (not on Hugging Face): `https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/NSTX_GPI/nstx_data_ornl_demo.bp` (4,442,425,977 bytes) and `.../NSTX_GPI/template_data.txt`, into `data\nstx-gpi\`.
   * Brown Samples (not on Hugging Face): `https://g-d0cd3f.fd635.8443.data.globus.org/raw-data/brown_synth/SDRBENCH-BROWN-33554433.tar.gz` (556,422,630 bytes). Unpack it into `data\brown-samples\` (Python tarfile with `filter="data"`) and delete the .tar.gz.
   * `python -I -u bench\sdrbench_download.py <drive>\SDRBench\data 12` does all of this (restartable). If Hugging Face slows to well under 1 MB/s per connection (on my main PC it dropped to about 50 KB/s after about 400 GB), stop it, save the Hugging Face listing as JSON (`[{"ds", "path", "size", "sha"}]`) and run `python -I -u bench\sdrbench_globus_fill.py <drive>\SDRBench\data <list.json> 8`: it streams the HACC multi-timestep and Hurricane ISABEL tar.gz archives from the Globus server (about 70-160 MB/s) and keeps only the missing files, each checked against the Hugging Face SHA-256. Then run sdrbench_download.py again for the rest.
* Use about 12 downloads at once: one connection gets only 1–28 MB/s from Hugging Face, while 12 together reached about 57 MB/s on my main PC. Write each file as `.part` and rename it only when its size and SHA-256 are right, so the download can be restarted and skips finished files. Never run anything that was downloaded.
* Expected sizes per dataset (GB, as on Hugging Face): basilisk-turbulence 46.2, cesm-atm 26.3, exaalt 4.4, exafel 10.4, hacc 150.2, hurricane-isabel 93.2, miranda 118.1, nwchem 19.4, nyx 6.4, qmcpack 0.6, s3d 55.0, scale-letkf 13.6, xgc 3.1, nstx-gpi 4.4, brown-samples (unpacked) about 0.8. Tell me if anything is missing or a check fails.
* Names: all these file names are plain ASCII, so the Windows ZIP rename rule should have nothing to do. Still check that no name has `..` or a character outside ASCII 0x20–0x7E. If any does, rename it in the local copy only (each such character → `_`, each run of 2+ dots → the same number of `_`, `_1`, `_2`… before the extension if the name exists, deepest paths first) and list the renames in `renamed_for_windows_zip.csv` in the results folder.

Use the existing scripts

* If bench/collections_matrix.py and bench/collections_report.py are in the code folder, use them as they are, so the results are comparable with my other PCs: set `MATRIX_GPU` to the discrete GPU's name, set `MATRIX_IGPU=` (empty), then `python -I -u bench\collections_matrix.py build\oclzip.exe <drive>\SDRBench\data <out-folder>`. Each sub-folder of `data` (each dataset) is one source. It is restartable: run the same command again to continue. Report: write `findings.html` (the `<li>` items) and `page-text.json` (`machine`, `how_tested`, `reps`, `devnames`), (add `"unit": "dataset"`, `"title"` and `"h1"` so the page says "Dataset" rather than "Collection"), then `python -I bench\collections_report.py <out-folder>\matrix.jsonl findings.html page-text.json report.html results.csv`. It prints the failed / mismatched counts, which must both be 0.
* If the scripts are not there, write equivalent ones that follow everything below.

What to run

* Each of the 15 datasets as one whole folder.
* ZIP only (`oclzip compress`). Do NOT run .ocpk XPRESS (`--level fast`) or .ocpk DEFLATE.
* Every chunk size: 1, 2, 4, 8, 16, 32, 64, 128, 256, 512 KiB and 1 MiB (`OCLZIP_CHUNK_KB`).
* 3 device sets: CPU, GPU (the discrete GPU) and CPU+GPU (`--device CPU+<GPU name>`). Do NOT use the iGPU in any run, and do NOT use `--device ALL`. If the PC has no discrete GPU, run CPU only and say so in the report.
* 1 run per cell (say so on the report). That is 15 × 11 × 3 = 495 oclzip runs.
* Plus one reference run per dataset with Windows' own ZIP: Explorer's "Send to > Compressed (zipped) folder" (zipfldr.dll), scripted with `bench\winbuiltin.ps1 explorer-zip <folder> <target.zip>` (time measured inside PowerShell). Run these 15 after all oclzip runs, never at the same time. Two things learned on my main PC:
   * Explorer builds the whole ZIP in `%TEMP%` and moves it to the target only at the end. On a PC whose C: drive is small this fails with "Output file write failure. Your disk could be full". Set `TEMP` and `TMP` for the PowerShell run to a folder on the data drive, and delete that folder after each run.
   * When Explorer hits a problem it shows an error popup even with its error UI turned off, then waits forever. If its PowerShell process uses no CPU for 3 minutes, stop it and record a failure (don't judge progress by the ZIP's size: it stays 22 bytes until the end). Explorer ran at 37–44 MB/s on one core on my main PC, so the 15 Windows ZIPs take about 4 hours in all; that is normal.
* Follow the rules in bench/TEST_MATRIX.md that keep the numbers honest: one compression at a time, nothing else heavy running (no downloads during the runs), write the archives to a different drive than the data if that drive is an SSD with room, otherwise the same drive (say which and why), and delete each archive after its run.
* Verify: every ZIP at the same chunk size must be byte-identical across all device sets (compare a CRC of each archive). Fully decompress and check the CPU ZIPs of the datasets up to 16 GiB, and check that every ZIP (Windows' too) holds one entry per source file. Explorer may use Deflate64, which Python can't inflate, so only count its entries.
* Runs take many hours (on my main PC about 0.5–1 GB/s for oclzip, so roughly 8–12 hours for the 495 runs, plus about 4 hours of Windows ZIPs), so run them in the background, keep Windows awake while they run, make the run restartable (skip finished runs), and keep me posted with "done / total runs" and a time estimate.

The output

* An HTML report in the same style as bench/report.html (same look, tables, chunk-size buttons, highlighted fastest device, "What the runs show" findings based only on the measured numbers, and a "How it was tested" paragraph with this PC's CPU, GPU and driver, RAM, drives and Windows version, saying the iGPU was left out on purpose, where the data came from and how it was checked). Leave out the .ocpk and "Scaling with processing units" sections. Keep the "Against Windows' own ZIP" table: per dataset, the Windows ZIP time, MB/s and space saved, next to oclzip's fastest setting (device set and chunk size), its MB/s and space saved, and how many times faster oclzip is.
* A CSV with one row per run (including the 15 Windows ZIP runs): dataset, files, source bytes, device set, chunk KiB, seconds, MB/s, archive bytes, space saved %, archive CRC, verified, limited by, and each device's share of the work.
* Put the results in a folder named after this PC's hardware (for example `results_SDRBench_<CPU>_<GPU>`), and tell me where it is. Keep the downloaded data afterwards unless I say to delete it.
