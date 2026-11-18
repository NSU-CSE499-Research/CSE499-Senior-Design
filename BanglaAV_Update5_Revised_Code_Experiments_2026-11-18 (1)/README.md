# BanglaAV — Update 5 (revised)
**Lag-uncertainty fusion and shift-consistent localization | 18 November 2026**

## What changed

This extension implements *trainable feature-level* alternatives to the single-delay correction used in the team's original LAV-DF pilot. Local-window correlation scores are aggregated into normalized weights over candidate audio–video offsets. Both raw and lag-marginalized features are retained by separate audio/visual temporal prediction heads. An additional training condition shifts audio by ±240 ms and penalizes prediction disagreement after explicit time-index mapping. This is a controlled method experiment rather than a score-level postprocessor.

The code was integrated into the team's Week 5 Kaggle notebook as five optional methods:

- `lum_raw_control`: identical 48-unit model with no alignment shift.
- `lum_hard_alignment`: maximum-support lag only.
- `lum_uniform_alignment`: average over all 11 candidate lags (negative control).
- `lum_soft_alignment`: correlation-weighted lag marginalization.
- `lum_soft_shift_consistency`: soft alignment plus paired-shift supervised/consistency loss.

The experiment scripts use the **same** 48-unit ReLU head capacity for each method. The notebook's original methods remain in place.

## What the experiment measured

The package contains a **numerical synthetic-feature** study, with realistic structure only in a limited sense: shared simulated speech activity, corresponding simulated lower-face *motion*, sparse changes to either or both modalities, equal benign-shift distributions for genuine and altered classes, and simulated noise. It is **not decoded video, lip crops, LAV-DF training, an evaluation of pretrained encoders, or Bengali performance**. Results must not be represented as real-video accuracy.

Across seeds 17, 29, 43 there are 768 training sequences, 288 development sequences and 480 held-out sequences, split by independently generated sample ID. Styles used during training/development are different from those in holdout. Each clip is 110 bins × 80 ms = 8.8 seconds. A common five-bin smoother, two-bin gap closing and three-bin minimum interval are applied to all methods. Development interval F1 determines each method's fixed operating threshold.

| Method | Mean F1@tIoU .50 | Mean edit recall | Wrong-modality alarms | Genuine-clip alarms |
|---|---:|---:|---:|---:|
| Raw | 0.373 | 0.342 | 81/240 | 15/120 |
| Hard lag | 0.319 | 0.271 | 65/240 | 11/120 |
| Uniform lag | 0.343 | 0.252 | 31/240 | 2/120 |
| Soft support | 0.360 | 0.281 | 50/240 | 7/120 |
| Soft support + consistency | 0.374 | 0.308 | 60/240 | 8/120 |

The combined method had comparable mean F1 to raw fusion and fewer wrong-modality and genuine alarms, **but lower edit recall**. The control with uniform averaging had fewer alarms yet a larger recall loss. No significance or real-world improvement is established.

## Folder guide

- `code/cse499b_update5_LUMSC.ipynb`: patched Week 5 notebook with the uncertainty-aware trainable variants. Data access is deliberately not bypassed.
- `code/cse499b_update5_CMEG.ipynb`: preceding Week 5 code; included for traceability.
- `code/cse499b_update4_LWCA.ipynb` and `code/original_update3.ipynb`: earlier versions for comparison.
- `code/update5_LUMSC_changes.diff`: full method integration diff.
- `research/lag_uncertainty.py`: local correlations, normalized lag support, feature fusion and time-shift mapping.
- `research/synthetic_feature_study.py`: explicitly numerical feature generator.
- `research/run_feature_study.py`: training, ablations, validation-only threshold selection and held-out evaluation.
- `research/consolidate_results.py` and `research/plot_study.py`: summary and plot generation.
- `tests/test_integration.py`: checks that the embedded notebook code compiles, matches the standalone features and can train its prediction heads on synthetic inputs.
- `results/feature_study/`: run protocol, aggregate and per-seed metrics, lag diagnostics, and trained synthetic heads.
- `results/integration_checks.json`: results of 35 checks.
- `report/BanglaAV_Update5_Revised.pdf` and `.tex`: two-page research report and editable source.

## Reproduce the study

Python 3.11+ is recommended. A CPU is sufficient; no LAV-DF media is needed for this synthetic study.

```bash
python -m pip install -r requirements.txt
export PYTHONPATH=research
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
python research/run_feature_study.py --output results/new_seed17 --seeds 17 --train-per-group 32 --dev-per-group 12 --holdout-per-group 20 --epochs 8
python research/run_feature_study.py --output results/new_seed29 --seeds 29 --train-per-group 32 --dev-per-group 12 --holdout-per-group 20 --epochs 8
python research/run_feature_study.py --output results/new_seed43 --seeds 43 --train-per-group 32 --dev-per-group 12 --holdout-per-group 20 --epochs 8
python tests/test_integration.py
```

Run each seed in its own process to keep memory bounded. Each call saves checkpoints and all development threshold grids to its requested folder. To recalculate the *shipped* summary from the shipped run folders:

```bash
python research/consolidate_results.py
python research/plot_study.py
```

The shipped results were obtained with the three seed calls above, then placed in `results/feature_study/seed_<seed>/`. Regenerating individual run folders does not overwrite the packaged official results. Run `consolidate_results.py` after copying new, compatible seed folders into `results/feature_study/` if you want to replace the summary. Please do not compare results across different generator versions without documenting that change.

## Kaggle integration and limitations

The new code paths were **compiled and smoke-tested on synthetic features**. The Kaggle notebook has **not been executed with permitted LAV-DF media in this update**, since the dataset and prior saved weights were not available to this environment. Therefore, none of the new synthetic heads is a trained LAV-DF checkpoint.

To obtain a real-data result, attach the authorized LAV-DF media in Kaggle and rerun all candidates on the identical source-respecting train/development split. Retune thresholds only on the permitted development data. Measure modality-specific AP@IoU .50/.75, interval F1, genuine false alarms, cross-modality attribution, clean and ±240-ms conditions. Preserve the locked final test until model selection is complete. No Bengali data was used and previously planned consent/ethics controls still apply.

## Important correction

An early generator version represented the face cue as raw mouth activity rather than the motion signal read by the original notebook. That exploratory run was discarded. **All metrics and checkpoints in this revised package were generated after correcting the face signal to frame-to-frame motion magnitude.** The lag estimation still shows substantial error (153.7-ms mean absolute error), explicitly documented in the report.
