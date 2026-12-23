#!/bin/sh
# Offline only. Intended for the complete local cache in this dated checkout.
set -eu
export PYTHONDONTWRITEBYTECODE=1
ANALYTICS_PY=${ANALYTICS_PY:-../paired_v2_20261214/private/env/bin/python}
test ! -f private/PAUSE
python3 -B - <<'PY'
from tracecheck import ALL
from batchio import BINS,path
missing={s:[b for b in BINS if not path(s,b).exists()] for s in ALL};missing={s:v for s,v in missing.items() if v}
if missing:raise SystemExit('not yet complete '+str(missing))
PY
python3 -B tests.py
python3 -B verify_dp.py --test
python3 -B certificates.py --test
python3 -B certificates.py
"$ANALYTICS_PY" -B test_stats.py
python3 -B tracecheck.py
python3 -B sourcecheck.py
python3 -B rule_ids.py
python3 -B feedback.py
python3 -B collect.py freeze
python3 -B feedback_check.py
python3 -B partitions.py
python3 -B collect.py score
"$ANALYTICS_PY" -B analysis.py
"$ANALYTICS_PY" -B extra_stats.py history
"$ANALYTICS_PY" -B extra_stats.py final
"$ANALYTICS_PY" -B delivery_stats.py
python3 -B propagation.py
"$ANALYTICS_PY" -B costs.py
python3 -B audit_results.py
