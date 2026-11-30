cd "$(dirname "$0")"; PY=../../../../.cache/cpu-vision-venv/Scripts/python.exe
for s in 0 1 2 3; do $PY run.py final $s 4 > log-final-$s.txt 2>&1 & done; wait
grep -q Traceback log-final-*.txt && { echo FAILED; exit 1; }
node score.js final default > scores3.txt; node score.js final t50g | tail -n 1 >> scores3.txt; echo finished >> scores3.txt
