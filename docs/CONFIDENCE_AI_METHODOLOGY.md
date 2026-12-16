# Confidence, Posture & Engagement Analysis AI — Methodology & Dataset Audit

**Module Location:** `backend/app/services/confidence/`  
**Training Script:** `backend/scripts/train_confidence_models.py`  
**Honesty Policy:** Presentation signals are a transparent weighted heuristic of observable cues (posture, framing, gaze direction, pace). Weights are not statistically validated. It is not a measure of a person's real confidence. No dataset accuracy, F1-score, or benchmark metric is reported unless measured directly on a real held-out split on this host. At the time of this report, none of the evaluated external datasets are bundled locally and `scikit-learn` / `xgboost` are not installed in the host Python environment (`backend/requirements-ml.txt` lists them for offline/workstation training).

---

## 1. Dataset Evaluation & Compatibility Audit

### 1.1 `ConfiDetect-Confidence-Posture-Dataset` (`Khubaib01/ConfiDetect-Confidence-Posture-Dataset`)
- **Availability:** Publicly listed on Hugging Face; **not downloaded locally** in this offline workspace.
- **License:** MIT License (permissive academic and commercial use with attribution).
- **Format & Features:** Tabular `.csv` of processed behavioral/posture numerical features (body orientation, movement dynamics, and skeletal tracking indicators such as MediaPipe-derived coordinates).
- **Labels:** Categorical classification labels mapping behavioral posture patterns to perceived confidence categories (e.g., confident vs. non-confident posture states).
- **Research Limitations:**
  - Perceived posture-based "confidence" annotations capture **observer body-language stereotypes**, not internal psychological confidence.
  - Full-body/standing posture features may not generalize to close-range front-facing mobile/laptop interview framing where lower body/hips are cropped out.
  - Exact column schema, subject count, and inter-rater reliability require downloading and auditing the CSV before training.

### 1.2 `MultiPosture` Dataset (Zenodo — MAmI Research Lab / Universidad de Castilla-La Mancha)
- **Availability:** Open-access on Zenodo; **not downloaded locally**.
- **License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**).
- **Format & Features:** CSV format; **4,800 frames** from **13 participants** in realistic home sitting environments; **no raw video/images**. Features are **33 input dimensions** ($11 \text{ joints} \times 3$ coordinates $x, y, z$) extracted using **MediaPipe Pose Heavy** and normalized relative to the **hip center**.
- **Labels:** Multi-task upper-body (`TUP` upright, `TLB` leaning backward, `TLF` leaning forward, `TLR` leaning right, `TLL` leaning left) and lower-body (`LAP`, `LWA`, `LCS`, `LCR`, `LCL`, `LLR`, `LLL`) classes.
- **Research Limitations:**
  - Small participant pool (**13 subjects**) creates high risk of subject-leakage overfitting under random frame splits; **strict subject-independent splitting (`GroupKFold` / `GroupShuffleSplit`) is mandatory**.
  - Contains **no facial, eye-gaze, or confidence labels**—sitting posture only.
  - Hip-center normalization assumes hip landmarks are visible, whereas front-facing interview cameras often capture head + shoulders only.
  - Does not explicitly separate `head_down` or `shoulder_imbalance` as standalone labels.

### 1.3 `FER2013` (ICML 2013 / Kaggle)
- **Availability:** Publicly hosted on Kaggle / academic mirrors; **not downloaded locally**.
- **License:** Commonly distributed under **ODbL** or **CC BY-NC-SA 4.0** (non-commercial restrictions on several mirrors).
- **Format & Features:** `fer2013.csv` containing `emotion` (`0–6`), `pixels` (2,304 grayscale values for **48×48** cropped faces), and `Usage` (`Training`, `PublicTest`, `PrivateTest`).
- **Labels:** 7 discrete emotion classes (`Angry`, `Disgust`, `Fear`, `Happy`, `Sad`, `Surprise`, `Neutral`).
- **Research Limitations:**
  - **Label mismatch & ethical conflict:** Discrete facial emotion classes do not represent interview presentation confidence, and emotion inference conflicts with this project's non-diagnostic privacy policy.
  - **48×48 low resolution** discards iris/gaze detail.
  - **Severe class imbalance** (`Disgust` < 600 samples vs. thousands for `Happy`/`Neutral`) and **high label noise** from automated web scraping.
  - **Decision:** Excluded from training; geometric MediaPipe facial ratios (`smile_ratio`, `mouth_open_ratio`, `eye_open_prob`) are used strictly as non-emotional observable signals.

---

## 2. Adopted Architecture & Ethical Design Decision

Because **reliable psychological confidence ground-truth labels are unavailable** across the audited datasets, the runtime system implements **observable posture, facial/gaze framing, engagement, and presentation delivery classification** instead of claiming psychological confidence measurement:

1. **`feature_extractor.py` (`ConfidenceFeatureExtractor`):** Reuses `app.schemas.vision.FrameObservation` and `app.services.computer_vision.feature_extractor` (zero duplicate MediaPipe math) to compute temporal window statistics (head pose means, shoulder/neck angles, movement counts, looking-away streaks, posture transitions).
2. **`posture_classifier.py` (`PostureClassifier`):** Classifies `upright_sitting`, `slouching`, `forward_leaning`, `excessive_backward_leaning`, `head_down`, `shoulder_imbalance` (or `unavailable`), with support for loading a trained calibrated `joblib` classifier when available.
3. **`engagement_analyzer.py` (`EngagementAnalyzer`):** Analyzes face visibility, eye direction, head movement, observable facial geometry, excessive body movement, repeated looking-away streaks, posture stability, and camera engagement score.
4. **`confidence_predictor.py` (`ConfidencePredictor`):** Aggregates validated component scores into three transparent presentation categories:
   - `"Low presentation confidence signals"`
   - `"Neutral presentation signals"`
   - `"Good presentation confidence signals"`
   (or `"Not Assessed"` when camera samples are absent).
   Explicitly records `calibrated_score_available: false` and `calibration_method` when operating on deterministic observable weights without an external calibrated ML artifact.
5. **`prediction_aggregator.py` (`PredictionAggregator`):** Emits the structured `ConfidenceAnalysisOutput` JSON (`timestamp`, `posture_classification`, `engagement_signals`, `face_analysis`, `confidence_category`, `estimated_presentation_score`, `feedback`, `model_version`, `limitations_disclaimer`).

---

## 3. Reproducible Subject-Independent Training Pipeline

Implemented in `backend/app/services/confidence/training.py` and `backend/scripts/train_confidence_models.py`:
- **Zero Test-Set Leakage:** `subject_independent_split()` partitions subjects into disjoint train and holdout test sets before any cross-validation or model fitting.
- **Cross-Validation on Train Split Only:** `make_group_kfold_splits()` runs subject-disjoint K-fold CV on the training split to compare **Random Forest** vs. **XGBoost** on macro/weighted **Precision**, **Recall**, **F1-score**, and **Confusion Matrix**.
- **Calibration & Single Holdout Evaluation:** The winning model is calibrated with `CalibratedClassifierCV(method="isotonic")` on training subjects and evaluated once on held-out test subjects.

### Running Training (When Optional ML Packages & CSV Dataset Are Present)
```powershell
cd backend
pip install -r requirements-ml.txt
python scripts/train_confidence_models.py --dataset-type multiposture --csv-path data/datasets/multiposture.csv --subject-col subject_id --label-col upper_label
```

---

## 4. Known Limitations
- **Deterministic Fallback Calibration:** Until an audited, ethically consented, subject-grouped interview delivery dataset is trained and loaded, `estimated_presentation_score` is an observable rubric indicator rather than an empirically calibrated probability.
- **Camera Geometry Sensitivity:** Front-facing mobile cameras placed below eye level can bias apparent head pitch (`head_down`) and shoulder width (`forward_leaning`).
- **Glasses & Lighting:** Low ambient lighting (`brightness_luma < 45`) or glare on glasses reduces iris/gaze and pose landmark stability.
