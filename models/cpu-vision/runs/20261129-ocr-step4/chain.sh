# default -> t50g -> rot, 4 shards each; scores at the end
cd "$(dirname "$0")"; PY=../../../../.cache/cpu-vision-venv/Scripts/python.exe
for v in default t50g rot; do
  for s in 0 1 2 3; do $PY run.py $v $s 4 > log-$v-$s.txt 2>&1 & done; wait
  grep -q Traceback log-$v-*.txt && { echo "FAILED $v"; exit 1; }
done
node score.js t50g default | tail -n 1 > scores.txt; node score.js rot default >> scores.txt; echo finished >> scores.txt
