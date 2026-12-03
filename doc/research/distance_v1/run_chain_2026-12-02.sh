#!/bin/zsh
# C1 → C2 → C3 の連続実行（承認範囲・計画 §10 の手順・採用した §7 規約どおり）。各段階の判定で止まる。
set -u
cd /Users/coro/project-master-root/python-backend
PY=/opt/miniconda3/envs/master-moc/bin/python
DV=../doc/research/distance_v1
run() { env -u PLAZA_API_DISABLED -u PLAZA_API_LEDGER $PY "$@"; }
remaining() { PLAZA_API_DISABLED=1 $PY -c "
import json
from plaza_backend.config import load_config, ledger_path
from plaza_backend.llm_client import Ledger
c=load_config(); u=Ledger(ledger_path(c), c['api']).totals()['cost_usd']
b=json.load(open('$DV/budget_dist.json')); print(round(b['ledger_at_approval_usd']+b['approved_additional_usd']-u-0.0001,4))"; }
echo "== C1 $(date)"
run analysis/dist_interp_diag.py --run-id dist-C1-eval --split eval --approve-cost-usd 0.15 || { echo "C1 run error"; exit 2; }
ST=$($PY -c "import json;print(json.load(open('$DV/dist-C1-eval/summary.json'))['c1_criterion']['status'])")
if [ "$ST" = "incomplete" ]; then
  R=$(remaining); echo "C1 incomplete → technical retry (cap $R)"
  run analysis/dist_interp_diag.py --run-id dist-C1-eval --split eval --retry-technical --approve-cost-usd $R
  ST=$($PY -c "import json;print(json.load(open('$DV/dist-C1-eval/summary.json'))['c1_criterion']['status'])")
fi
echo "C1 status: $ST"
[ "$ST" = "pass" ] || { echo "STOP: C1 not pass ($ST) → C2 に進まない"; exit 3; }
echo "== C2 $(date)"
run analysis/dist_persona.py --run-id dist-C2-t0 --approve-cost-usd 9.20 --trial-start 0 --trials 1
R=$(remaining); echo "== C2 retry technical (cap $R) $(date)"
run analysis/dist_persona.py --run-id dist-C2-t0 --resume --retry-technical --approve-cost-usd $R
echo "== C3 $(date)"
R=$(remaining); C=$($PY -c "print(min(9.20, $R))")
run analysis/dist_persona.py --run-id dist-C3-t1 --approve-cost-usd $C --trial-start 1 --trials 1
R=$(remaining); echo "== C3 retry technical (cap $R) $(date)"
run analysis/dist_persona.py --run-id dist-C3-t1 --resume --retry-technical --approve-cost-usd $R
echo "== done $(date)  remaining $(remaining)"
