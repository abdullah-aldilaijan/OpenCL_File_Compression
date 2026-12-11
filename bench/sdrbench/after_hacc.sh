# Waits for HACC's runs to end, saves them, deletes the HACC data, downloads the other 14, runs them.
D=/c/oclzip_collections/sdrbench
R=/c/oclzip_collections/results_SDRBench_i9-13900H_RTX5060-Laptop
busy() { powershell -NoProfile -Command "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*bench/collections_matrix.py*' }).Count"; }
until grep -q "^== start hacc runs" $D/run.log 2>/dev/null; do sleep 60; done
idle=0; while [ $idle -lt 3 ]; do if [ "$(busy | tr -d '\r')" = "0" ]; then idle=$((idle+1)); else idle=0; fi; sleep 60; done
mkdir -p $R/raw
cp /c/SDRBench/out/matrix.jsonl $R/raw/matrix_hacc.jsonl; cp $D/run.log $R/raw/run_hacc.log; cp $D/download.log $R/raw/download_hacc.log
n=$(grep -c '"source": *"hacc"' /c/SDRBench/out/matrix.jsonl)
echo "== HACC rows saved: $n $(date)" >> $D/run.log
if [ "$n" -lt 34 ]; then echo "== HACC has only $n of 34 rows, stopping before deleting anything" >> $D/run.log; exit 1; fi
rm -rf /c/SDRBench/data/hacc && echo "== HACC data deleted $(date)" >> $D/run.log
cd $D && PYTHONIOENCODING=utf-8 python -I -u download_sdrbench.py 'C:\SDRBench\data' get exaalt basilisk-turbulence cesm-atm exafel nyx hurricane-isabel miranda nwchem qmcpack s3d xgc scale-letkf nstx-gpi brown-samples >> download.log 2>&1
if grep -q "^== .* FAILED" download.log; then echo "== a download FAILED, runs not started $(date)" >> run.log; exit 1; fi
echo "== start other 14 runs $(date)" >> run.log
sh $D/run_sdr.sh >> run.log 2>&1
cp /c/SDRBench/out/matrix.jsonl $R/raw/matrix.jsonl; cp run.log $R/raw/run.log; cp download.log $R/raw/download.log
echo "== ALL RUNS DONE $(date)" >> run.log
