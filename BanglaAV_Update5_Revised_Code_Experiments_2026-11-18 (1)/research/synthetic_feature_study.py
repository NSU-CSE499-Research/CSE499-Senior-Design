"""Controlled synthetic *feature-level* benchmark; not real-media performance.

The generative model has shared content plus independent modality features,
partial replacements, benign offsets balanced by class, and held-out edit styles.
Neither ground-truth edit times nor synthetic true offsets are passed to the
alignment feature constructor. This test establishes implementation behavior
only; it cannot establish deepfake detection performance in LAV-DF or Bangla.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.ndimage import gaussian_filter1d
from lag_uncertainty import shift_audio

DT=.08
KINDS=('genuine','audio_only','visual_only','both')
STYLES=('abrupt','crossfade','smooth','synchronous')

def shift(x,k):
    return np.asarray(x)[np.clip(np.arange(len(x))-k,0,len(x)-1)]

def pulse_train(rng,n):
    z=np.zeros(n,float)
    for _ in range(rng.integers(9,17)):
        center=rng.uniform(0,n)
        width=rng.uniform(1,4)
        z+=rng.uniform(.45,1.8)*np.exp(-.5*((np.arange(n)-center)/width)**2)
    z=gaussian_filter1d(z,.7)
    z=(z-z.mean())/(z.std()+1e-6)
    return z

def generate(seed,kind,style,condition='mixed',n=110):
    rng=np.random.default_rng(seed)
    if kind not in KINDS or style not in STYLES:raise ValueError((kind,style))
    speech=pulse_train(rng,n)
    nuisance=int(rng.choice([-3,-2,0,2,3])) if condition=='mixed' else {'clean':0,'plus240':3,'minus240':-3}[condition]
    mouth=speech+.30*rng.normal(size=n)
    audio=shift(speech,nuisance)+.30*rng.normal(size=n)
    audio_raw=audio.copy();mouth_raw=mouth.copy()
    ya=np.zeros(n,'f');yv=np.zeros(n,'f')
    s=int(rng.integers(20,70));length=int(rng.integers(8,16));e=s+length
    # The reference edit lies on each modality's actual 80-ms sample timeline.
    if kind!='genuine':
        if kind in ('audio_only','both'):
            ya[s:e]=1
            alt=pulse_train(rng,n)
            mix={'abrupt':1.0,'crossfade':.75,'smooth':.55,'synchronous':.85}[style]
            env=np.ones(length)*mix
            if style in ('crossfade','smooth'):
                edge=min(4,length//3)
                env[:edge]=np.linspace(0,mix,edge)
                env[-edge:]=np.linspace(mix,0,edge)
            audio[s:e]=audio[s:e]*(1-env)+alt[s:e]*env
        if kind in ('visual_only','both'):
            vs=s if kind!='both' else s+int(rng.choice([-2,-1,0,1,2]))
            ve=vs+length;yv[vs:ve]=1
            alt=pulse_train(rng,n) if style!='synchronous' else shift(audio,-nuisance)
            mix={'abrupt':1.0,'crossfade':.75,'smooth':.55,'synchronous':.85}[style]
            env=np.ones(length)*mix
            if style in ('crossfade','smooth'):
                edge=min(4,length//3)
                env[:edge]=np.linspace(0,mix,edge);env[-edge:]=np.linspace(mix,0,edge)
            mouth[vs:ve]=mouth[vs:ve]*(1-env)+alt[vs:ve]*env
    # Independent within-modality forensic descriptors; weaker in held-out styles.
    artifact_a=np.abs(audio-audio_raw)
    artifact_v=np.abs(mouth-mouth_raw)
    sharp_a=np.abs(np.gradient(audio));sharp_v=np.abs(np.gradient(mouth))
    # Descriptors are deliberately imperfect. Test families differ in artifact strength.
    amp={'abrupt':1.8,'crossfade':1.4,'smooth':1.0,'synchronous':.9}[style]
    A=np.column_stack([audio,sharp_a,
         gaussian_filter1d(audio,.9),
         .48*rng.normal(size=n)+amp*artifact_a,
         .5*rng.normal(size=n)+.4*amp*np.abs(np.gradient(artifact_a))])
    V=np.column_stack([mouth,sharp_v,
         gaussian_filter1d(mouth,.9),
         .48*rng.normal(size=n)+amp*artifact_v,
         .5*rng.normal(size=n)+.4*amp*np.abs(np.gradient(artifact_v))])
    # Compression-like degradation is applied equally to genuine and altered.
    if rng.random()<.30:
        A+=rng.normal(0,.12,A.shape)
        V+=rng.normal(0,.12,V.shape)
    f=dict(A=A.astype('f'),V=V.astype('f'),ap=(audio+.03*rng.normal(size=n)).astype('f'),vp=np.abs(np.diff(mouth,prepend=mouth[0])).astype('f'))
    return dict(f=f,ya=ya,yv=yv,kind=kind,style=style,condition=condition,
                nuisance=int(nuisance),seed=int(seed),edit=(s,e))

def make_split(split,seed,per_group):
    # Entire synthetic identities/sequences independently drawn for each split.
    styles={'train':('abrupt','crossfade'), 'dev':('abrupt','crossfade'),
            'holdout':('smooth','synchronous')}[split]
    c=[]
    for sty in styles:
        for kind in KINDS:
            for i in range(per_group):
                idseed=seed*1000003+{'train':11,'dev':23,'holdout':37}[split]*20003+STYLES.index(sty)*521+KINDS.index(kind)*977+i*11
                rec=generate(idseed,kind,sty)
                rec['id']=f'{split}/{sty}/{kind}/{i:03d}'
                c.append(rec)
    return c
