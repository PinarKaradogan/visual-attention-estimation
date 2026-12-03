"""Yalnız geliştirme: sentetik oturumlarla model eğitip kaydeder (P6-05, #62).

Gerçek model #59'un `--save-model` adımında 14 oturumla eğitilir. Bu yardımcı, o gelene kadar
canlı prototipin uçtan uca denenebilmesi içindir; ürettiği model **sonuç değildir** ve
sürüm bilgisine `purpose = development-synthetic` yazılır. Sentetik öznitelik dağılımı gerçek
MediaPipe çıktısından farklıdır; kararları anlamlı değildir.

Örnek:
    python -m visual_attention.live.dev_model --model m1 --out local_data/models/dev_m1.pkl
"""

from __future__ import annotations

import argparse
from pathlib import Path

from visual_attention.labeling import SessionType
from visual_attention.methods.baselines import M0RuleModel
from visual_attention.methods.m1 import M1RandomForest
from visual_attention.methods.model_io import PURPOSE_DEV_SYNTHETIC, save_model
from visual_attention.synthetic import (
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)
from visual_attention.windowing import build_windows


def train_dev_model(model_name: str = "m1", n_participants: int = 4, fps: float = 15.0):
    """Sentetik senaryolu oturumlarla eğitilmiş model ve kullanılan oturum kodları."""
    if model_name not in ("m0", "m1"):
        raise ValueError("model 'm0' ya da 'm1' olmalı")
    cfg = SyntheticConfig.noiseless(fps=fps)
    windows = []
    sessions = []
    for pid in synthetic_participants(n_participants):
        s = generate_synthetic_session(pid, SessionType.SCENARIO, config=cfg)
        windows += build_windows(
            s.features, s.duration_ms, nominal_fps=s.fps, label_intervals=s.label_intervals
        )
        sessions.append(s.session_id)
    model = (
        M1RandomForest(inner_splits=min(3, n_participants))
        if model_name == "m1"
        else (M0RuleModel(inner_splits=min(3, n_participants)))
    )
    model.fit(windows)
    return model, sessions


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", choices=("m0", "m1"), default="m1")
    ap.add_argument(
        "--out", type=Path, default=None, help="Boşsa local_data/models/dev_<model>.pkl"
    )
    ap.add_argument("--participants", type=int, default=4, help="Sentetik katılımcı sayısı")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    out = args.out or Path("local_data/models") / f"dev_{args.model}.pkl"
    model, sessions = train_dev_model(args.model, args.participants)
    path = save_model(
        model,
        out,
        feature_version="synthetic",
        purpose=PURPOSE_DEV_SYNTHETIC,
        sessions=sessions,
        overwrite=args.overwrite,
    )
    print(f"Geliştirme modeli (sentetik, sonuç değildir): {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
