# visual-attention-estimation

[![CI](https://github.com/PinarKaradogan/visual-attention-estimation/actions/workflows/ci.yml/badge.svg)](https://github.com/PinarKaradogan/visual-attention-estimation/actions/workflows/ci.yml)

Estimating visual attention state and focus time during paper-based desk work with computer
vision. A webcam video is turned into per-frame face, hand and phone features (MediaPipe),
2-second windows are classified (M0 rule model, M1 Random Forest), and a timeline resolver
gives one decision per second: `MATERYAL`, `TELEFON`, `DIS_YON` or `BELIRSIZ`.

No raw video, frame, participant data or trained model is in this repository. Everything here
can be checked on a clean machine with the code and synthetic data only (see
[Verify without data](#verify-without-data)).

## Contents
1. [Setup (Windows)](#setup-windows)
2. [Model files](#model-files-not-in-git)
3. [Verify without data](#verify-without-data)
4. [Workflow with real recordings](#workflow-with-real-recordings)
5. [Live prototype](#live-prototype)
6. [Deviations and limitations](#deviations-and-limitations)
7. [Data and privacy](#data-and-privacy)

## Setup (Windows)

### Requirements
- Python 3.11.9
- Git

### Installation

PowerShell:
```powershell
git clone https://github.com/PinarKaradogan/visual-attention-estimation.git
cd visual-attention-estimation
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

cmd:
```bat
git clone https://github.com/PinarKaradogan/visual-attention-estimation.git
cd visual-attention-estimation
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

All commands below are run from the repository root with the package on the path:

| Shell | Activate the environment | Package path |
| --- | --- | --- |
| PowerShell | `.\.venv\Scripts\Activate.ps1` | `$env:PYTHONPATH = "src"` |
| cmd | `.venv\Scripts\activate.bat` | `set PYTHONPATH=src` |

After activation `python` is the project's Python. (If PowerShell blocks `Activate.ps1`, call
`.\.venv\Scripts\python.exe` directly instead of `python`.)

### Validation
```powershell
python -m pip check
python -m pytest
python -m ruff check .
```

Expected result: all tests pass (tests that need a MediaPipe model file are skipped when it is
missing, as in CI) and Ruff reports no errors. CI runs the same three commands on every pull
request.

## Model files (not in Git)
MediaPipe model files are downloaded separately into `models/` (ignored by Git).

| File | Used by | Source | License |
| --- | --- | --- | --- |
| `models/face_landmarker.task` | `features/face.py` (P4-02) | https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task ([model card](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker)) | Apache 2.0 |
| `models/efficientdet_lite0.tflite` | `features/phone.py` (P4-04) | https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite ([model card](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0), int8, SHA-256 `0720bf24…c723bb`) | Apache 2.0 |
| `models/hand_landmarker.task` | `features/hand.py` (P4-03) | https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task ([model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full)) | Apache 2.0 |

PowerShell:
```powershell
New-Item -ItemType Directory -Force models
Invoke-WebRequest https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task -OutFile models/face_landmarker.task
Invoke-WebRequest https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite -OutFile models/efficientdet_lite0.tflite
Invoke-WebRequest https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task -OutFile models/hand_landmarker.task
```

cmd (`curl` is included in Windows 10/11):
```bat
mkdir models
curl -L -o models\face_landmarker.task https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
curl -L -o models\efficientdet_lite0.tflite https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite
curl -L -o models\hand_landmarker.task https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
```

The model files are needed for feature extraction and the live prototype, not for the
synthetic check below.

## Verify without data
The whole evaluation pipeline (windows → LOSO → timeline resolver → per-second metrics) can be
run end to end on **synthetic** sessions. The synthetic data is generated from a fixed seed, so
every machine gets the same files and the same numbers.

```powershell
python -m visual_attention.synthetic
python -m visual_attention.experiments --features local_data/synthetic_demo/features --labels local_data/synthetic_demo/labels --results local_data/synthetic_demo/results
```

- The first command writes 8 sessions (synthetic participants P901–P904, `SCENARIO` and `FREE`)
  to `local_data/synthetic_demo/`: features in the same format as real extraction and ELAN
  label files in the same format as the human labels. It does not overwrite an existing folder
  unless `--overwrite` is given; `--scenario-only` makes it faster.
- The second command runs the majority baseline, M0 and M1 with leave-one-subject-out (about
  1–2 minutes on a laptop CPU) and prints the summary.
- **These numbers are not results.** Synthetic features are much easier than real MediaPipe
  output; they only show that the code runs and is reproducible.

## Workflow with real recordings

### 1. Extract features from a recorded video
Research sessions are recorded to a file first and processed in FILE mode (video time comes
from the file, not the wall clock). No frames are ever written.

```powershell
python -m visual_attention.features --video <path-to-video>/P01_SCENARIO.mp4 --session-id P01_SCENARIO
```

- Needs the three model files above in `models/` (`--models` to change).
- `--no-phone` / `--no-hand` turn a component off (its status becomes `NOT_EVALUATED`); the face
  component is always on.
- Output (ignored by Git): `local_data/derived_features/<feature_version>/<session_id>.csv` with
  one `FeatureRecord` per processed frame, and `<session_id>.meta.json` with source information
  (resolution, FPS, dropped/skipped frames, processing FPS).
- An existing file is not overwritten unless `--overwrite` is given.

### 2. Label the videos in ELAN
Human labels are made in ELAN with the template in `docs/elan/` and exported as tab-delimited
text to `local_data/labels/<participant>_<session>_r1_<annotator>.txt`. Rules and export
settings: [docs/labeling-protocol.md](docs/labeling-protocol.md) and
[docs/elan/README.md](docs/elan/README.md).

### 3. Run the experiment
```powershell
python -m visual_attention.experiments --save-model
```

- Pairs every feature file in `local_data/derived_features/` with its label file in
  `local_data/labels/` and stops with a clear message if one is missing. The pilot (P00) is left
  out.
- Evaluates the majority baseline, M0 and M1 with leave-one-subject-out: both sessions of the
  test person are held out together, and all tuning (θ, hyper-parameters) is done on the training
  people only.
- Results go to `local_data/results/<time>/`: `session_results.csv`, `predictions.csv`,
  `fold_params.json`, `summary.json`, `run.json` (versions, data sources, command).
- `--save-model` then trains M1 on all sessions with the same selection procedure and saves it
  to `local_data/models/` (`.pkl` + `.json`) for the live prototype. This model is not used for
  evaluation.

### Python API: reading features and building windows
```python
from visual_attention.storage import FeatureStore
from visual_attention.windowing import build_windows

store = FeatureStore()  # local_data/derived_features
records = store.read("<feature_version>", "P01_SCENARIO")
meta = store.read_meta("<feature_version>", "P01_SCENARIO")
windows = build_windows(records, session_duration_ms=1_200_000, nominal_fps=meta["nominal_fps"])
```

- Windows are `[t, t+2000)` with a 1 s step; only windows that fit in the session are built.
- Each `WindowRecord` has mean/std/delta of the numeric features, `face_detected_ratio`,
  `phone_visible_ratio`, `hand_detected_ratio`, frame count and coverage. Empty windows are
  invalid (`EMPTY`).
- Pass `label_intervals=` (human ELAN intervals) to fill `train_label` with the protocol rule
  (labeling-protocol.md §5.3). Missing evidence is never counted as `MATERYAL`.

## Live prototype
Runs on the webcam and prints one decision per second. The camera image is never shown or
written to disk; only numbers are logged.

```powershell
python -m visual_attention.live --model-path local_data/models/<model>.pkl --minutes 20
```

- `--model-path` is a model saved by `experiments --save-model` (its `.json` must be next to
  it). Only model files produced by this project are loaded; never open a `.pkl` from elsewhere.
- Other options: `--camera` (index, default 0), `--phone-every N` (search the phone every N-th
  frame, default every frame), `--width/--height` (default 640×480), `--models`, `--quiet`.
  Stop early with Ctrl+C; the summary is still written.
- Output (ignored by Git): `local_data/live/LIVE_<date>_<time>.csv` (one row per second) and
  `.summary.json` with the session summary and the H5 measurements: processed FPS, per-frame
  processing time, decision delay, face detection ratio and `BELIRSIZ` ratio.
- Without a real model, a development model can be trained on synthetic data:
  `python -m visual_attention.live.dev_model`. It is marked `development-synthetic`, the live
  command warns about it, and its decisions are not meaningful.

## Deviations and limitations
Differences from the project application (v5) and what they mean for the results:

- **Camera:** the available camera is a Logitech C310 (720p, fixed focus, clip mount), below the
  planned minimum (1080p, autofocus, tripod). It does not deliver MJPG, so recording and the
  live prototype use 640×480 at 30 FPS. <!-- TODO: risk register reference (#64 says R22) -->
- **Storage:** raw videos are kept only on an encrypted (BitLocker) USB drive and opened from it;
  they are not copied to the team's computers or to any cloud service. Labels move by USB too.
- **Participants:** <!-- TODO(Pınar): team members as participants — wording and reference -->
- **Plan B for speed not needed:** with the phone searched on every frame the live pipeline ran
  at 18.8 processed FPS (decision delay median 39 ms) on a team laptop without GPU, above the
  ≥ 10 FPS target, so sparse phone detection and lower resolution were not used. The formal
  20-minute H5 test with the final M1 model is reported separately (P6-06).
- **Macro F1 is reported with coverage:** seconds predicted `BELIRSIZ` and reference transition
  (`GECIS`) seconds are left out of macro F1, so every F1 value is given together with its
  coverage.
- **Small sample:** results come from a small number of participants evaluated with
  leave-one-subject-out; they are not a population estimate.
- **Live camera FPS:** the webcam reports no nominal FPS, so the window `coverage_ratio` is empty
  in live mode; the models do not use this field.

## Data and privacy
- `local_data/` (features, labels, results, models, live logs) and `models/` are ignored by Git
  and are never committed. Before a commit, check `git status` for label or data files.
- Raw video, frames, screenshots and participant names are never shared through messaging or
  cloud services.
- Do not commit `.venv/` or secrets.
