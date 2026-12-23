#!/bin/sh
# Run from this experiment directory after the initial map, genT and reference batches.
set -eu
export PYTHONDONTWRITEBYTECODE=1
: "${WORKERS:=2}"
export WORKERS
python3 -Bu pipeline.py genD,genR,genC,genM,genS,genU,revD,revR,revU,calD,calDx,calR,calRx
test ! -f private/PAUSE
python3 -Bu gate.py
python3 -Bu pipeline.py judgeD,judgeR,judgeC,judgeM,judgeS,judgeUx,judgeT,judgeDx,judgeRx
test ! -f private/PAUSE
