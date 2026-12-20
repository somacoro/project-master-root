#!/bin/zsh
cd /Users/coro/project-master-root/python-backend
export PLAZA_API_DISABLED=1
PY=/opt/miniconda3/envs/master-moc/bin/python
LOG=../doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a/verification/final_rerun_second_half.log
echo "# pw-dev-v13 後半: 最終のコードでの前半・後半の全単位の通し（$(date '+%Y-%m-%d %H:%M:%S')）" > $LOG
for c in b_registry c_routes d_trees e_lawn_paving; do echo "### v13 $c $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13.py $c >> $LOG 2>&1; echo "exit $c $?" >> $LOG; done
for c in f_roof g_stage h_setup j_roof_social; do echo "### v13_objects $c $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_objects.py $c --procs 6 >> $LOG 2>&1; echo "exit $c $?" >> $LOG; done
echo "### v13_objects i_compute $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_objects.py i_compute --procs 6 >> $LOG 2>&1; echo "exit i_compute $?" >> $LOG
for c in h1_regress h3_meaning h4_unsupp; do echo "### h2 $c $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_h2.py $c >> $LOG 2>&1; echo "exit $c $?" >> $LOG; done
echo "### h2 h2_weights $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_h2.py h2_weights --procs 7 >> $LOG 2>&1; echo "exit h2_weights $?" >> $LOG
for c in h5_fh h6_fake; do echo "### h2b $c $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_h2b.py $c >> $LOG 2>&1; echo "exit $c $?" >> $LOG; done
echo "### h2b h7_compare $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_h2b.py h7_compare --procs 3 >> $LOG 2>&1; echo "exit h7_compare $?" >> $LOG
for c in h8_diag h10_estimate figures; do echo "### h2b $c $(date +%H:%M:%S)" >> $LOG; $PY analysis/spatial_step2_pw_v13_h2b.py $c >> $LOG 2>&1; echo "exit $c $?" >> $LOG; done
echo "### done $(date +%H:%M:%S)" >> $LOG
