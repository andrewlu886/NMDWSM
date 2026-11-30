cd "$(dirname "$0")"; PY=../../../../.cache/cpu-vision-venv/Scripts/python.exe
for s in 0 1 2 3; do $PY run.py boxes $s 4 > log-boxes-$s.txt 2>&1 & done; wait
grep -q Traceback log-boxes-*.txt && { echo FAILED; exit 1; }
node score.js boxes default > scores2.txt; echo finished >> scores2.txt
