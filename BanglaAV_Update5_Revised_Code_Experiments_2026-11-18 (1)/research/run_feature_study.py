"""Execute held-out feature-level ablation of lag-uncertainty marginalization.

Usage: python research/run_feature_study.py --output results/feature_study --seeds 17 29 43
No benchmark clips, LAV-DF media, or subject audio are used by this experiment.
"""
from __future__ import annotations
import argparse,csv,json,time
from pathlib import Path
import numpy as np
import torch
from torch import nn
from lag_uncertainty import design,shift_audio,valid_indices,lag_support
from synthetic_feature_study import make_split

MODES=('raw','hard','uniform','soft','soft_cons')
DT=.08

def collect(rows,mode,channel,paired=False):
    X=[];Y=[];X2=[];Y2=[];PAIR=[];D=[]
    for r in rows:
        f=r['f'];n=len(f['ap'])
        typ='soft' if mode=='soft_cons' else mode
        x=design(f,typ)
        y=r['ya' if channel=='a' else 'yv']
        X.append(x);Y.append(y)
        if paired:
            # A benign audio shift and explicit bin-to-bin label correspondence.
            k=3 if (r['seed']%2) else -3
            shiftedf=shift_audio(f,k)
            xx=design(shiftedf,typ)
            if channel=='a':
                yy=np.zeros(n,'f'); yy[valid_indices(n,k)+k]=y[valid_indices(n,k)]
                src=valid_indices(n,k);dst=src+k
            else:
                yy=y.copy();src=valid_indices(n,k);dst=src
            X2.append(xx);Y2.append(yy)
            PAIR.append((src,dst))
    return dict(X=np.stack(X).astype('f'),Y=np.stack(Y).astype('f'),
                X2=np.stack(X2).astype('f') if paired else None,
                Y2=np.stack(Y2).astype('f') if paired else None,PAIR=PAIR)

class Head(nn.Module):
    def __init__(self,dim):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(dim,48),nn.ReLU(),nn.Linear(48,1))
    def forward(self,x):return self.net(x).squeeze(-1)

def fit(data,dev,seed,channel,reg=0.0,epochs=9):
    torch.manual_seed(seed+ (100 if channel=='v' else 0));torch.set_num_threads(2)
    X=data['X'];Y=data['Y'];M,S=X.reshape(-1,X.shape[-1]).mean(0),X.reshape(-1,X.shape[-1]).std(0)
    S=np.maximum(S,.001)
    x=torch.from_numpy(np.clip((X-M)/S,-7,7));y=torch.from_numpy(Y)
    xd=torch.from_numpy(np.clip((dev['X']-M)/S,-7,7));yd=torch.from_numpy(dev['Y'])
    if data['X2'] is not None: x2=torch.from_numpy(np.clip((data['X2']-M)/S,-7,7));y2=torch.from_numpy(data['Y2'])
    nnmodel=Head(X.shape[-1]);optimizer=torch.optim.AdamW(nnmodel.parameters(),lr=.001,weight_decay=1e-4)
    pos=float((Y.size-Y.sum())/max(1,Y.sum()));weight=torch.tensor(min(pos,14.0))
    bce=nn.BCEWithLogitsLoss(pos_weight=weight)
    best=np.inf;best_state=None;logs=[]
    n=len(x);inds=np.arange(n)
    rng=np.random.default_rng(seed+1301)
    for epoch in range(epochs):
        order=rng.permutation(n)
        nnmodel.train()
        for batch in np.array_split(order,max(1,int(np.ceil(n/64)))):
            logits=nnmodel(x[batch]);loss=bce(logits,y[batch])
            if data['X2'] is not None:
                alt=nnmodel(x2[batch])
                loss=.5*loss+.5*bce(alt,y2[batch])
                if reg>0:
                    differences=[]
                    for row_i in batch:
                        src,dst=data['PAIR'][int(row_i)]
                        # Consistency uses only valid (unpadded), corresponding times.
                        j=int(np.flatnonzero(batch==row_i)[0])
                        a=logits[j,src].sigmoid()
                        b=alt[j,dst].sigmoid()
                        differences.append(((a-b)**2).mean())
                    loss=loss+reg*torch.stack(differences).mean()
            optimizer.zero_grad();loss.backward();optimizer.step()
        nnmodel.eval()
        with torch.no_grad():
            vl=float(bce(nnmodel(xd),yd))
        logs.append({'epoch':epoch+1,'dev_weighted_bce':vl})
        if vl<best-1e-4:
            best=vl;best_state={k:v.detach().clone() for k,v in nnmodel.state_dict().items()}
    nnmodel.load_state_dict(best_state)
    return nnmodel,dict(mean=M.tolist(),scale=S.tolist(),best_dev_loss=best,history=logs)

def score_model(head,stat,X):
    Z=torch.from_numpy(np.clip((X-np.asarray(stat['mean']))/np.maximum(np.asarray(stat['scale']),.001),-7,7).astype('f'))
    with torch.no_grad():return head(Z).sigmoid().cpu().numpy()

def spans(x,threshold):
    # Fixed 5-bin smoothing and 2-bin gap closing for all methods; not tuned on holdout.
    arr=np.asarray(x,float)
    filt=np.convolve(arr,np.ones(5)/5,mode='same')
    mask=filt>=threshold
    runs0=[]
    d=np.diff(np.r_[False,mask,False].astype(int))
    a=np.flatnonzero(d==1);b=np.flatnonzero(d==-1)
    for lo,hi in zip(a,b):
        if runs0 and lo-runs0[-1][1]<=2:runs0[-1]=(runs0[-1][0],int(hi))
        else:runs0.append((int(lo),int(hi)))
    return [pair for pair in runs0 if pair[1]-pair[0]>=3]

def iou(a,b):
    z=max(0,min(a[1],b[1])-max(a[0],b[0]))
    un=(a[1]-a[0])+(b[1]-b[0])-z
    return z/un if un else 0.

def match(pred,truth):
    used=set();tp=0
    for p in sorted(pred,key=lambda z: z[0]):
        candidates=[(iou(p,t),j) for j,t in enumerate(truth) if j not in used]
        if candidates:
            q,j=max(candidates)
            if q>=.5:used.add(j);tp+=1
    return np.array([tp,len(pred)-tp,len(truth)-tp],int)

def evaluate(rows,pred,th,condition=None):
    count=np.zeros(3,int);wrong=0;total_opposite=0;genuine=0;ngenuine=0
    for r,p in zip(rows,pred):
        if condition is not None and condition!=r['condition']:continue
        audio=spans(p['a'],th);vis=spans(p['v'],th)
        count+=match(audio,spans(r['ya'],.5));count+=match(vis,spans(r['yv'],.5))
        if r['kind']=='audio_only':wrong+=int(bool(vis));total_opposite+=1
        if r['kind']=='visual_only':wrong+=int(bool(audio));total_opposite+=1
        if r['kind']=='genuine':genuine+=int(bool(audio or vis));ngenuine+=1
    tp,fp,fn=count
    return dict(tp=int(tp),fp=int(fp),fn=int(fn),
                interval_f1=float(2*tp/(2*tp+fp+fn)) if 2*tp+fp+fn else 0.,
                interval_recall=float(tp/(tp+fn)) if tp+fn else 0.,
                interval_precision=float(tp/(tp+fp)) if tp+fp else 0.,
                wrong_modality=int(wrong),wrong_den=int(total_opposite),
                genuine_alarms=int(genuine),genuine_den=int(ngenuine))

def select_threshold(rows,pred):
    candidates=[]
    for th in np.round(np.arange(.15,.91,.05),3):
        m=evaluate(rows,pred,float(th))
        candidates.append(dict(th=float(th),**m))
    best=max(candidates,key=lambda z:(z['interval_f1'],-z['genuine_alarms'],-z['wrong_modality']))
    return best,candidates

def lag_diag(rows):
    # Diagnostic lag error is computed AFTER obtaining the estimated lag, not fed to model.
    err=[]
    for row in rows:
        w,h,profile,rel=lag_support(row['f'])
        estimated=int(np.arange(-5,6)[w.argmax()])
        err.append(dict(id=row['id'],kind=row['kind'],style=row['style'],
                        true_nuisance_bins=int(row['nuisance']),
                        hard_estimate_bins=estimated,
                        abs_error_ms=round(abs(estimated-row['nuisance'])*80,3),
                        uncertainty_entropy=h,reliability=rel))
    return err

def write_csv(path,rows):
    if not rows:return
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def run_one(seed,out,train_n=42,dev_n=15,hold_n=25,epochs=9):
    train=make_split('train',seed,train_n);dev=make_split('dev',seed+55,dev_n);hold=make_split('holdout',seed+99,hold_n)
    print('seed',seed,'train',len(train),'dev',len(dev),'holdout',len(hold),flush=True)
    # Cache feature tensors - no ground-truth targets enter feature construction.
    caches={}
    for name,rows in (('train',train),('dev',dev),('holdout',hold)):
        for mode in MODES:
            caches[name,mode]={ch:collect(rows,mode,ch,paired=(name=='train' and mode=='soft_cons')) for ch in ('a','v')}
    all_metrics=[];all_grid=[];model_dir=out/f'seed_{seed}'/'models';model_dir.mkdir(parents=True,exist_ok=True)
    for mode in MODES:
        results={}
        for ch in ('a','v'):
            reg=.45 if mode=='soft_cons' else 0.
            head,stat=fit(caches['train',mode][ch],caches['dev',mode][ch],seed,ch,reg=reg,epochs=epochs)
            torch.save({'state_dict':head.state_dict(),'stats':stat,'seed':seed,'mode':mode,'channel':ch},model_dir/f'{mode}_{ch}.pt')
            for part in ('dev','holdout'):
                X=caches[part,mode][ch]['X']
                scores=score_model(head,stat,X)
                results.setdefault(part,{})[ch]=scores
        for part,rows in (('dev',dev),('holdout',hold)):
            results[part]=[{ch:results[part][ch][i] for ch in ('a','v')} for i in range(len(rows))]
        winner,grid=select_threshold(dev,results['dev'])
        all_grid.extend([dict(seed=seed,model=mode,**z) for z in grid])
        m=evaluate(hold,results['holdout'],winner['th'])
        all_metrics.append(dict(seed=seed,model=mode,threshold=winner['th'],
                                dev_interval_f1=winner['interval_f1'],**m))
        print(' ',mode,'th',winner['th'],'hold F1',round(m['interval_f1'],3),'recall',round(m['interval_recall'],3),'wrong',m['wrong_modality'],'genuine',m['genuine_alarms'],flush=True)
    write_csv(out/f'seed_{seed}'/'development_grid.csv',all_grid)
    write_csv(out/f'seed_{seed}'/'heldout_metrics.csv',all_metrics)
    write_csv(out/f'seed_{seed}'/'lag_diagnostics.csv',lag_diag(hold))
    return all_metrics

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='results/feature_study')
    p.add_argument('--seeds',type=int,nargs='+',default=[17,29,43]);p.add_argument('--train-per-group',type=int,default=42)
    p.add_argument('--dev-per-group',type=int,default=15);p.add_argument('--holdout-per-group',type=int,default=25)
    p.add_argument('--epochs',type=int,default=9)
    a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    t=time.time();allrows=[]
    for seed in a.seeds:
        allrows+=run_one(seed,out,a.train_per_group,a.dev_per_group,a.holdout_per_group,a.epochs)
    write_csv(out/'summary_per_seed.csv',allrows)
    summary=[]
    for mode in MODES:
        sub=[r for r in allrows if r['model']==mode]
        rec={'model':mode,'replicates':len(sub)}
        for k in ('interval_f1','interval_recall','interval_precision'):
            rec[k+'_mean']=round(float(np.mean([r[k] for r in sub])),5)
            rec[k+'_sd']=round(float(np.std([r[k] for r in sub],ddof=1)) if len(sub)>1 else 0,5)
        for k in ('tp','fp','fn','wrong_modality','wrong_den','genuine_alarms','genuine_den'):
            rec[k+'_total']=int(sum(r[k] for r in sub))
        summary.append(rec)
    write_csv(out/'summary_aggregate.csv',summary)
    with open(out/'protocol.json','w') as f:
        json.dump(dict(created_utc=None,study='synthetic feature-level only',step_seconds=.08,
            seconds_per_clip=110*.08,model='48-unit ReLU temporal MLP',
            splits={'train_styles':['abrupt','crossfade'],'dev_styles':['abrupt','crossfade'],
                    'holdout_styles':['smooth','synchronous']},seeds=a.seeds,
            train_clips_per_seed=8*a.train_per_group,dev_clips_per_seed=8*a.dev_per_group,
            holdout_clips_per_seed=8*a.holdout_per_group,
            conditions='benign global offsets [-3,-2,0,2,3] bins balanced by class; 30% added noise',
            thresholds='independently tuned on development by interval F1@IoU0.50',
            early_checkpoint='dev weighted BCE',
            methods=MODES,training_epochs=a.epochs,consistency_weight=.45,
            caveat='No LAV-DF media, real lip features, model bundle, or Bengali speech measured.'),f,indent=2)
    print('seconds',round(time.time()-t,1),flush=True)

if __name__=='__main__':main()
