# Research reasoning and boundary of claims

**Motivation:** Prior LAV-DF pilot: raw fusion AP50 0.254; delay-aware interval F1 0.258; delay-aware false alarms 5/25 genuine development clips. These were single-seed development metrics selected on the same development set as thresholds. The Week 4 LWCA extension was tested on simulated signals. The previous Week 5 CAMEG design applied a score-level gate to simulated probability tracks. None proves robustness to an imposed real audio--video offset.

**Literature comparison:**

1. Anshul et al., *Intra-modal and Cross-modal Synchronization for Audio-visual Deepfake Detection and Temporal Localization*, ICCV 2025: intra-/cross-modal synchronization is an existing research direction.
2. Anshul et al., *A-V Representation Learning via Audio Shift Prediction for Multimodal Deepfake Detection and Temporal Localization*, WACV 2026: self-supervised audio shift prediction is already published; shift equivariance is not claimed here as invented.
3. Koutlis and Papadopoulos, *AuViRe*, WACV 2026: cross-modal speech reconstruction for temporal localization is already published.
4. Wang et al., *Improving deepfake detection with predictive inter-modal alignment and feature reconstruction in audio-visual asynchrony scenarios*, Information Fusion 127 (2026): robust alignment under asynchrony already studied.

**Local methodological question:** Does representing uncertain lag as a distribution of plausible offsets, rather than a single lag, help the existing lightweight two-stream temporal heads remain correctly localized under benign shifts? Can a paired benign-shift loss improve this without misassigning audio and video time labels?

**Implementation:** 16-bin local windows, 8-bin hop, median correlation profile across windows, support softmax T=.15 over ±5 bins; retain raw A,V with marginalized A,V and diagnostics; optional paired-shift BCE + valid-bin consistency MSE (lambda .45). Same temporal MLP dimension and decision rules for controls.

**Observed evidence:** In numerical synthetic features, the combined variant reduced genuine and wrong-modality alarms relative to raw, but lost interval recall; mean interval F1 was almost unchanged. Uniform alignment similarly reduced alarms while losing more edits. Lag recovery error remains high. This weakens any immediate claim that uncertainty fusion *improves localization*. This result is worth preserving because it identifies the need for a better motion/energy relationship, calibrated lag support, and real-data testing.

**Not established:** No claim of state of the art, first-in-field method, superior LAV-DF results, Bengali accuracy, significance, production-grade confidence calibration, or external generator generalization. Synthetic unseen style != real unseen generator.

**Next discriminating experiment:** The real-media study must compare raw, LWCA, soft support, and soft + shift consistency at matched event recall on the *same* permitted development split, with +240/-240-ms offsets and all relevant annotations transformed onto one time basis. If the shift-consistent variant fails at matched recall, do not advance it to the closed test.
