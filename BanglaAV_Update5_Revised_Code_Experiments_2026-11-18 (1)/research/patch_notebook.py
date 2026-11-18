"""Embed the uncertainty-fusion code into Update 5 Kaggle notebook, without Kaggle imports."""
import json,difflib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=json.loads((ROOT/'code'/'cse499b_update5_CMEG.ipynb').read_text())
cell=source['cells'][9]
s=''.join(cell['source'])
assert 'def robust_alignment(' in s and 'def design(f,kind):' in s
lib=(ROOT/'research'/'lag_uncertainty.py').read_text()
lib=lib.replace('from __future__ import annotations','')
for a,b in [('DT=','LUM_DT='),('LAGS','LUM_LAGS'),('TAPS','LUM_TAPS'),('_z(', '_lum_z('),('_r(', '_lum_r('),('lag_support(', 'lum_lag_support('),('def design(', 'def lum_design('),('shift_audio(', 'lum_shift_audio('),('valid_indices(', 'lum_valid_indices(')]:
    lib=lib.replace(a,b)
# Since LUM_TAPS alias is now separate, it does not overwrite the notebook's TAPS.
s=s.replace('def design(f,kind):', lib+'\n\ndef design(f,kind):\n    if kind in ("lum_raw", "lum_hard", "lum_soft", "lum_uniform"):\n        return lum_design(f,kind[4:])',1)
needle='if USE_SHIFT_CONSISTENCY:\n    MODELS["delay_without_consistency"]'
insert='''MODELS.update({
    "lum_raw_control":{"a":"lumraw_a","v":"lumraw_v"},
    "lum_hard_alignment":{"a":"lumhard_a","v":"lumhard_v"},
    "lum_uniform_alignment":{"a":"lumuniform_a","v":"lumuniform_v"},
    "lum_soft_alignment":{"a":"lumsoft_a","v":"lumsoft_v"},
    "lum_soft_shift_consistency":{"a":"lumcons_a","v":"lumcons_v"},
})
if USE_SHIFT_CONSISTENCY:
    MODELS["delay_without_consistency"]'''
assert needle in s
s=s.replace(needle,insert,1)
old='kind="robust_delay" if typ=="robust" else ("delay" if typ=="delay0" else typ)'
new='kind={"lumraw":"lum_raw", "lumhard":"lum_hard", "lumuniform":"lum_uniform", "lumsoft":"lum_soft", "lumcons":"lum_soft"}.get(typ, "robust_delay" if typ=="robust" else ("delay" if typ=="delay0" else typ))'
assert old in s
s=s.replace(old,new)
s=s.replace('augment=USE_SHIFT_CONSISTENCY)', 'augment=(USE_SHIFT_CONSISTENCY or typ=="lumcons"))')
s=s.replace('penalty=.5 if typ in ("delay","robust") and USE_SHIFT_CONSISTENCY else 0.)','penalty=.45 if typ=="lumcons" else (.5 if typ in ("delay","robust") and USE_SHIFT_CONSISTENCY else 0.))')
old='typ="robust_delay" if typ=="robust" else ("delay" if typ=="delay0" else typ)'
new='typ={"lumraw":"lum_raw", "lumhard":"lum_hard", "lumuniform":"lum_uniform", "lumsoft":"lum_soft", "lumcons":"lum_soft"}.get(typ, "robust_delay" if typ=="robust" else ("delay" if typ=="delay0" else typ))'
assert old in s
s=s.replace(old,new)
cell['source']=[z+'\n' for z in s.splitlines()]
source['cells'][0]['source']=['## 1 · Settings - Update 5: lag uncertainty and shift consistency\n']
source['cells'][8]['source']=['## 5 · Baselines, consensus alignment, and lag-uncertainty fusion\n']
source['metadata'].setdefault('research_extension',{})['name']='Lag Uncertainty Marginalization and Shift Consistency'
output=ROOT/'code'/'cse499b_update5_LUMSC.ipynb'
output.write_text(json.dumps(source,ensure_ascii=False,indent=1))
original=''.join(json.loads((ROOT/'code'/'cse499b_update5_CMEG.ipynb').read_text())['cells'][9]['source']).splitlines(True)
modified=''.join(cell['source']).splitlines(True)
(ROOT/'code'/'update5_LUMSC_changes.diff').write_text(''.join(difflib.unified_diff(original,modified,fromfile='Update5_CMEG_cell9',tofile='Update5_LUMSC_cell9')))
print(output,len(modified),'lines')
