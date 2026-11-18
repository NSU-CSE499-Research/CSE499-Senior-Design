"""Aggregate independent single-seed runs with fixed protocol and clear provenance."""
from pathlib import Path
import csv,json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
target=ROOT/'results'/'feature_study';target.mkdir(exist_ok=True)
sources={seed:target/f'seed_{seed}' for seed in (17,29,43)}
all_rows=[]; lag=[]
for seed,path in sources.items():
    dest=path
    with open(dest/'heldout_metrics.csv') as f: all_rows+=list(csv.DictReader(f))
    with open(dest/'lag_diagnostics.csv') as f:lag+=list(csv.DictReader(f))
def outcsv(path,rows):
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
outcsv(target/'summary_per_seed.csv',all_rows)
summary=[]
for method in ('raw','hard','uniform','soft','soft_cons'):
    rows=[r for r in all_rows if r['model']==method]
    d=dict(model=method,seeds=3)
    for field in ('interval_f1','interval_recall','interval_precision'):
        values=[float(r[field]) for r in rows];d[field+'_mean']=round(np.mean(values),4);d[field+'_sd']=round(np.std(values,ddof=1),4)
        d[field+'_range']=f'{min(values):.3f}-{max(values):.3f}'
    for field in ('tp','fp','fn','wrong_modality','wrong_den','genuine_alarms','genuine_den'):
        d[field+'_sum']=sum(int(r[field]) for r in rows)
    d['wrong_modality_rate']=round(d['wrong_modality_sum']/d['wrong_den_sum'],4)
    d['genuine_alarm_rate']=round(d['genuine_alarms_sum']/d['genuine_den_sum'],4)
    summary.append(d)
outcsv(target/'summary_aggregate.csv',summary)
lag_err=np.array([float(z['abs_error_ms']) for z in lag])
lag_stats=dict(n=len(lag),mean_mae_ms=round(np.mean(lag_err),2),median_mae_ms=round(np.median(lag_err),2),
               exactly_correct_frac=round(np.mean(lag_err==0),4),
               within_one_bin_frac=round(np.mean(lag_err<=80),4),
               mean_entropy=round(np.mean([float(z['uncertainty_entropy']) for z in lag]),4))
(target/'lag_summary.json').write_text(json.dumps(lag_stats,indent=2))
# Experimental circumstances; do not label this real-media benchmark.
(target/'protocol.json').write_text(json.dumps({
 'date':'2026-11-18','study':'synthetic feature-level training benchmark, not LAV-DF',
 'training_clips_per_seed':256,'development_clips_per_seed':96,'holdout_clips_per_seed':160,
 'seeds':[17,29,43],'total_clips_across_seeds_and_splits':1536,
 'holdout_clips_total':480,'holdout_modality_label_intervals':480,
 'synthetic_media':False,'holdout_edit_styles':['smooth','synchronous'],
 'train_dev_edit_styles':['abrupt','crossfade'],
 'clip_length_bins':110,'bin_s':0.08,
 'benign_nuisance_offsets_bins':[-3,-2,0,2,3],
 'both_modalities_receive_same_nuisance_offset_distribution':'nuisance is not a forgery label',
 'model':'48-unit ReLU temporal MLP, 8 epochs, train-only normalization',
 'training_loss':'weighted BCE, with shift paired-view BCE + 0.45 MSE consistency for soft_cons',
 'validation':'independent threshold optimizing per-method development interval F1@tIoU.50',
 'holdout':'separate random sequences + different edit families; never used to tune thresholds',
 'postprocessing':'five-bin moving average, <=2-bin gap merge, minimum 3-bin interval',
 'important_limit':'not actual media; clinical/prod confidence/novelty claim not supported'
},indent=2))
print('Merged',len(all_rows),'rows. Lag diagnostics',lag_stats)
for r in summary:print(r['model'],r['interval_f1_mean'],r['interval_recall_mean'],f"{r['wrong_modality_sum']}/240",f"{r['genuine_alarms_sum']}/120")
