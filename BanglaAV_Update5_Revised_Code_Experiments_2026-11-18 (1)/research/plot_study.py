import csv,json,sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];out=R/'figures';out.mkdir(exist_ok=True)
with open(R/'results'/'feature_study'/'summary_aggregate.csv') as f:rows=list(csv.DictReader(f))
labels={'raw':'Raw features','hard':'Hard lag','uniform':'Uniform lag','soft':'Soft lag','soft_cons':'Soft + consistency'}
names=[labels[x['model']] for x in rows];x=np.arange(len(rows))
f1=np.array([float(r['interval_f1_mean']) for r in rows]);sds=np.array([float(r['interval_f1_sd']) for r in rows]);
fig,ax=plt.subplots(figsize=(8,3.1));ax.errorbar(x,f1,yerr=sds,fmt='o',linewidth=1.3,capsize=4)
ax.set_xticks(x,names,rotation=12,ha='right');ax.set_ylim(0,.58);ax.set_ylabel('Interval F1 @ temporal IoU 0.50');ax.set_title('Held-out synthetic feature sequences, three training seeds');ax.grid(axis='y',alpha=.2)
fig.tight_layout();fig.savefig(out/'interval_f1_seeds.png',dpi=180);plt.close(fig)
rec=np.array([float(r['interval_recall_mean']) for r in rows]);wrong=np.array([float(r['wrong_modality_rate']) for r in rows]);g=np.array([float(r['genuine_alarm_rate']) for r in rows]);
fig,ax=plt.subplots(figsize=(8.2,3.1));width=.26
ax.bar(x-width,rec,width,label='Edit interval recall');ax.bar(x,wrong,width,label='Wrong modality clip alarm');ax.bar(x+width,g,width,label='Genuine clip alarm');ax.set_xticks(x,names,rotation=12,ha='right');ax.set_ylim(0,.51);ax.set_ylabel('Rate');ax.set_title('More conservative outputs can also lose genuine edits');ax.legend(fontsize=8,ncols=3,loc='upper right');ax.grid(axis='y',alpha=.2)
fig.tight_layout();fig.savefig(out/'error_recall_tradeoff.png',dpi=180);plt.close(fig)
from lag_uncertainty import lag_support
from synthetic_feature_study import generate
rec=generate(1001,'audio_only','crossfade');w,ent,profile,reliability=lag_support(rec['f'])
fig,ax=plt.subplots(figsize=(6,2.4));ax.bar(np.arange(-5,6)*80,w,width=55)
ax.axvline(rec['nuisance']*80,linestyle='--',label='Known synthetic offset');ax.set_xlabel('Candidate audio lag (ms)');ax.set_ylabel('Normalized support');ax.set_title(f'Example: uncertainty retained; entropy={ent:.2f}');ax.legend(fontsize=8);fig.tight_layout();fig.savefig(out/'lag_support_example.png',dpi=180);plt.close(fig)
print('figures built')
