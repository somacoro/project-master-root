#!/bin/zsh
# 2026-12-03: 現行 N/S/H/M の C2 の残り（試行0）→ 再見積もり → C3（試行1）。承認: 累積 35 USD（台帳の絶対上限 48.62863）、
# 運用上限 max_calls_total 8000・max_output_tokens_total 1200000（budget_dist.json の operational_caps）。凍結 distP-31bce4a55a33
# （追補 freeze_addendum_2026-12-03.md）。再開・再試行は --trial-start・--trials を明示する。C3 は完遂の見込みがある時だけ始める。
set -u
cd /Users/coro/project-master-root/python-backend
PY=/opt/miniconda3/envs/master-moc/bin/python
DV=../doc/research/distance_v1
FZ=$DV/freeze_dist_persona_2026-12-03.json
run() { env -u PLAZA_API_DISABLED -u PLAZA_API_LEDGER $PY "$@"; }
free() { PLAZA_API_DISABLED=1 $PY "$@"; }
used() { free -c "
from plaza_backend.config import load_config, ledger_path
from plaza_backend.llm_client import Ledger
c=load_config(); print(round(Ledger(ledger_path(c), c['api']).totals()['cost_usd'],6))"; }
remaining() { free -c "
import json
from plaza_backend.config import load_config, ledger_path
from plaza_backend.llm_client import Ledger
c=load_config(); u=Ledger(ledger_path(c), c['api']).totals()['cost_usd']
b=json.load(open('$DV/budget_dist.json')); print(round(b['ledger_at_approval_usd']+b['approved_additional_usd']-u-0.0001,4))"; }

C2CAP=6.00
U0=$(used); echo "== C2 pass1 $(date)  ledger $U0  cap +$C2CAP"
run analysis/dist_persona.py --run-id dist-C2-t0 --resume --retry-technical --trial-start 0 --trials 1 --approve-cost-usd $C2CAP --freeze $FZ
U1=$(used); R2=$($PY -c "print(round($C2CAP-($U1-$U0),4))"); echo "== C2 pass2 (technical retry) $(date)  ledger $U1  cap +$R2"
if $PY -c "import sys; sys.exit(0 if $R2>0.3 else 1)"; then
  run analysis/dist_persona.py --run-id dist-C2-t0 --resume --retry-technical --trial-start 0 --trials 1 --approve-cost-usd $R2 --freeze $FZ
fi
echo "== C2 report $(date)  ledger $(used)"
free analysis/dist_persona_report.py $DV/dist-C2-t0
free analysis/dist_c0_check.py $DV/dist-C2-t0 --layout-seed 303 > /dev/null
COMPLETE=$($PY -c "import json;print(json.load(open('$DV/dist-C2-t0/report_v3/report.json'))['complete'])")
echo "C2 complete: $COMPLETE"
[ "$COMPLETE" = "True" ] || { echo "STOP: C2 が完了していない → C3 は始めない（待機）"; exit 3; }

echo "== C3 estimate $(date)"
free analysis/dist_budget_estimate.py --basis-run $DV/dist-C2-t0 --dialogs 72 --out $DV/dist-C3-t1/estimate_before_start_2026-12-03.json
[ $? -eq 0 ] || { echo "STOP: C3 の完遂見込みが承認範囲に収まらない → 待機"; exit 4; }
R=$(remaining); echo "== C3 pass1 $(date)  cap +$R"
run analysis/dist_persona.py --run-id dist-C3-t1 --resume --trial-start 1 --trials 1 --approve-cost-usd $R --freeze $FZ
R=$(remaining); echo "== C3 pass2 (technical retry) $(date)  cap +$R"
if $PY -c "import sys; sys.exit(0 if $R>0.3 else 1)"; then
  run analysis/dist_persona.py --run-id dist-C3-t1 --resume --retry-technical --trial-start 1 --trials 1 --approve-cost-usd $R --freeze $FZ
fi
echo "== C3 report $(date)"
free analysis/dist_persona_report.py $DV/dist-C3-t1
free analysis/dist_c0_check.py $DV/dist-C3-t1 --layout-seed 303 > /dev/null
echo "== done $(date)  ledger $(used)  remaining $(remaining)"
