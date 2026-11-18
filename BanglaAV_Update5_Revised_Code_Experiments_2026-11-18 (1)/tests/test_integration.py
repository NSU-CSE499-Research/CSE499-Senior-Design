"""Standalone checks against the exact updated Kaggle notebook cell."""
import sys,json
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'research'))
from lag_uncertainty import design,lag_support,shift_audio,valid_indices
from synthetic_feature_study import generate

def run():
    checks=[]
    def chk(name,passed):
        checks.append(dict(check=name,result='PASS' if passed else 'FAIL'))
        assert passed,name
    for kind in ('genuine','audio_only','visual_only','both'):
        rec=generate(345+len(checks),kind,'abrupt')
        f=rec['f']
        w,e,s,rel=lag_support(f)
        chk('lag_weights_sum_'+kind,abs(float(w.sum())-1)<1e-7)
        chk('lag_entropy_bounds_'+kind,0<=e<=1.0001)
        chk('lag_support_is_finite_'+kind,np.isfinite(w).all())
        data={k:design(f,k) for k in ('raw','hard','soft','uniform')}
        chk('same_dimensions_'+kind,len({v.shape for v in data.values()})==1)
        chk('soft_finite_'+kind,np.isfinite(data['soft']).all())
        chk('soft_differs_or_has_valid_zero_fallback_'+kind,(not np.allclose(data['soft'],data['raw'])) or (np.argmax(w)==5 and e==0))
    f=generate(999,'audio_only','crossfade')['f']
    shifted=shift_audio(f,3)
    chk('shift_preserves_video',np.array_equal(f['V'],shifted['V']))
    chk('shift_reindexes_audio',np.allclose(f['A'][:-3],shifted['A'][3:]))
    idx=valid_indices(len(f['ap']),3)
    chk('shift_mapping_in_bounds',((idx+3)<len(f['ap'])).all())
    n=json.loads((ROOT/'code'/'cse499b_update5_LUMSC.ipynb').read_text())
    for i,c in enumerate(n['cells']):
        if c['cell_type']=='code':compile(''.join(c['source']),f'cell{i}','exec')
    chk('all_notebook_code_cells_compile',True)
    gl=dict(np=np,average_precision_score=average_precision_score,
            USE_SHIFT_CONSISTENCY=False,DATA_SEED=2026,HIDDEN=48,EPOCHS=2)
    exec(''.join(n['cells'][9]['source']),gl)
    chk('notebook_has_five_new_models',all(z in gl['MODELS'] for z in ('lum_raw_control','lum_hard_alignment','lum_uniform_alignment','lum_soft_alignment','lum_soft_shift_consistency')))
    for kind in ('lum_raw','lum_hard','lum_uniform','lum_soft'):
        actual=gl['design'](f,kind)
        ref=design(f,kind[4:])
        chk('embedded_feature_equivalence_'+kind,np.allclose(actual,ref,atol=1e-6))
    # Train both variants on synthetic features; no media or labels used in alignment.
    X=gl['design'](f,'lum_soft')
    yy=np.zeros(len(X),'f');yy[20:32]=1
    h,log=gl['fit_head'](X,yy,X.copy(),X,yy,17,0.)
    chk('notebook_neural_head_trains',len(log)>=1 and np.isfinite(gl['score'](h,X)).all())
    h2,log2=gl['fit_head'](X,yy,np.roll(X,3,axis=0),X,yy,17,.45)
    chk('notebook_consistency_branch_trains',len(log2)>=1 and np.isfinite(gl['score'](h2,X)).all())
    out=ROOT/'results'/'integration_checks.json';out.write_text(json.dumps(dict(passed=sum(z['result']=='PASS' for z in checks),total=len(checks),checks=checks),indent=2))
    print(len(checks),'integration checks PASS')
if __name__=='__main__':run()
