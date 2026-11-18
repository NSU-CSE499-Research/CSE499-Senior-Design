"""Lag-uncertainty marginalization (LUM) for the BanglaAV temporal pilot.

Research prototype: retain a distribution of plausible global offsets estimated
from local speech-motion correlation instead of committing to a single lag.
Scores are support weights, NOT calibrated posterior probabilities.
It never reads edit labels, category, or known synthetic lag.

Input f: {'A': (T,Da), 'V': (T,Dv), 'ap':(T,), 'vp':(T,)}.
'A'/'V' are the notebook's same-timeline features, 'ap' audio energy and
'vp' lower-face motion. Outputs: contextual features and diagnostics.
"""
from __future__ import annotations
import numpy as np

DT=.08
LAGS=np.arange(-5,6,dtype=np.int32)
TAPS=(-2,0,2)

def _z(x):
    x=np.asarray(x,np.float64)
    sd=float(np.std(x))
    return np.clip((x-x.mean())/max(sd,1e-5),-6,6)

def _r(x,y):
    x=x-np.mean(x);y=y-np.mean(y)
    d=np.linalg.norm(x)*np.linalg.norm(y)
    return float(np.dot(x,y)/d) if d>1e-8 else 0.

def lag_support(f,window=16,hop=8,temperature=.15,max_lag=5):
    """Return support weights, normalized entropy, and lag scores.

    Robust median over local correlation *profiles* limits the influence of
    locally changed speech/lip intervals. Ambiguity is retained via softmax.
    These are normalized heuristic support weights, not Bayesian confidence.
    """
    ap=np.abs(np.diff(np.asarray(f['ap'],float),prepend=float(f['ap'][0])))
    vp=np.asarray(f['vp'],float)
    n=len(ap)
    lags=np.arange(-max_lag,max_lag+1,dtype=np.int32)
    w=np.zeros(len(lags),float);w[max_lag]=1.
    if n<2*max_lag+int(window) or np.std(ap)<1e-6 or np.std(vp)<1e-6:
        return w,0.,np.zeros(len(lags)),0.
    ap=_z(ap);vp=_z(vp)
    central=np.arange(max_lag,n-max_lag)
    starts=list(range(0,len(central)-window+1,hop))
    if not starts or starts[-1]!=len(central)-window:
        starts.append(len(central)-window)
    rows=[]
    for a in starts:
        t=central[a:a+window]
        if np.std(vp[t])<.13:continue
        sc=np.array([_r(ap[t+k],vp[t]) for k in lags])
        if np.max(sc)<.08:continue
        rows.append(sc)
    if len(rows)<2:
        return w,0.,np.zeros(len(lags)),0.
    values=np.median(np.asarray(rows),axis=0)
    # Low absolute correlation: keep uncertainty, but avoid spurious realignment.
    peak=float(values.max())
    if peak<.14:
        return w,0.,values,0.
    z=(values-values.max())/float(temperature)
    ww=np.exp(z);ww/=ww.sum()
    # The support is informational, not fitted to synthetic true lag.
    entropy=float(-np.sum(ww*np.log(ww+1e-12))/np.log(len(ww)))
    reliability=float(np.clip(peak,0,1)*(1-entropy))
    return ww,entropy,values,reliability

def design(f,mode='soft',return_diagnostics=False):
    """Construct aligned features for raw, hard-offset or uncertain soft modes.

    Same temporal taps and neural-head capacity can be used for all variants.
    Edit labels are not inputs. No score-only postprocessing is involved.
    """
    A=np.asarray(f['A'],np.float32);V=np.asarray(f['V'],np.float32)
    ap=np.asarray(f['ap'],np.float32);vp=np.asarray(f['vp'],np.float32)
    n=len(ap)
    if A.ndim!=2 or V.ndim!=2 or len(A)!=n or len(V)!=n or len(vp)!=n:
        raise ValueError('Inconsistent feature lengths')
    if mode not in ('raw','hard','soft','uniform'):
        raise ValueError('mode must be raw, hard, soft, or uniform')
    w,ent,profile,confidence=lag_support(f)
    if mode=='raw':
        weights=np.zeros(len(LAGS));weights[5]=1.;ent=0.;confidence=0.
    elif mode=='hard':
        weights=np.zeros(len(LAGS));weights[int(np.argmax(w))]=1.;ent=0.
    elif mode=='uniform':
        weights=np.full(len(LAGS),1./len(LAGS));ent=1.;confidence=0.
    else:
        weights=w
    ix=np.arange(n)
    Aa=np.stack([A[np.clip(ix+int(k),0,n-1)] for k in LAGS])
    Vv=np.stack([V[np.clip(ix-int(k),0,n-1)] for k in LAGS])
    ap_a=np.stack([ap[np.clip(ix+int(k),0,n-1)] for k in LAGS])
    # Preserve independent raw A,V streams (also protects synchronized dual fakes).
    mixedA=np.tensordot(weights,Aa,axes=(0,0))
    mixedV=np.tensordot(weights,Vv,axes=(0,0))
    cross=np.abs(ap_a-vp[None,:])
    ex=np.dot(weights,cross)
    vxc=np.sqrt(np.maximum(0,np.dot(weights,cross*cross)-ex*ex))
    avg_lag=float(np.dot(weights,LAGS))
    cross_features=np.column_stack([ap,vp,np.abs(ap-vp),ex,vxc,
                                     np.full(n,avg_lag/5),np.full(n,ent),
                                     np.full(n,confidence),
                                     np.repeat(weights[None,:],n,axis=0)])
    base=np.column_stack([A,V,mixedA,mixedV,cross_features])
    ctx=np.concatenate([base[np.clip(ix+k,0,n-1)] for k in TAPS],axis=1).astype(np.float32)
    if return_diagnostics:
        return ctx,dict(lags=LAGS.tolist(),weights=weights.tolist(),
                        entropy=float(ent),confidence=float(confidence),
                        expected_lag_bins=avg_lag,hard_lag_bins=int(LAGS[np.argmax(w)]),
                        support_profile=np.asarray(profile).tolist())
    return ctx

def shift_audio(f,k):
    """Benign audio-timestamp shift by k bins, with edge replication.

    y_audio follows the audio content to t+k; y_video remains at t.
    Valid-index masks must exclude padded endpoints in training/evaluation.
    """
    if not isinstance(k,(int,np.integer)) or abs(k)>=len(f['ap']):
        raise ValueError('Invalid shift')
    n=len(f['ap']);idx=np.clip(np.arange(n)-k,0,n-1)
    out={z:np.asarray(f[z]).copy() for z in ['A','V','ap','vp']}
    out['A']=out['A'][idx];out['ap']=out['ap'][idx]
    return out

def valid_indices(n,k):
    return np.arange(max(0,-k),min(n,n-k),dtype=int)
