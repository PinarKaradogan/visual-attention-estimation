"""Eğitilmiş pencere modelinin kaydı ve okunması (P6-05 #62; kaydı #59 da kullanır).

Biçim: `<ad>.pkl` (pickle ile model nesnesi) ve yanında `<ad>.json` (sürüm bilgisi).
Model dosyaları `local_data/models/` altında durur ve Git'e girmez.

Güvenlik: pickle yalnız bu projenin kendi ürettiği dosyalardan yüklenir. `load_model`
yanındaki .json yoksa ya da yüklenen nesne beklenen model türü değilse dosyayı reddeder;
yine de başkasından gelen bir .pkl dosyası hiçbir zaman açılmamalıdır.
"""

from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from visual_attention.methods.baselines import M0RuleModel
from visual_attention.methods.m1 import M1RandomForest

MODEL_FORMAT_VERSION = "model-io-0.1.0"
SUPPORTED_MODELS: tuple[type, ...] = (M0RuleModel, M1RandomForest)

PURPOSE_EXPERIMENT = "experiment"
"""Gerçek oturumlarla eğitilmiş model (#59 `--save-model`)."""
PURPOSE_DEV_SYNTHETIC = "development-synthetic"
"""Yalnız geliştirme: sentetik oturumlarla eğitilmiş, sonuç değildir."""


@dataclass(frozen=True, slots=True)
class LoadedModel:
    model: Any
    meta: dict[str, Any]

    @property
    def is_development(self) -> bool:
        return self.meta.get("purpose") == PURPOSE_DEV_SYNTHETIC


def _meta_path(path: Path) -> Path:
    return path.with_suffix(".json")


def save_model(
    model: Any,
    path: str | Path,
    *,
    feature_version: str,
    purpose: str = PURPOSE_EXPERIMENT,
    sessions: list[str] | None = None,
    overwrite: bool = False,
) -> Path:
    """Eğitilmiş modeli `.pkl`, sürüm bilgisini yanındaki `.json` dosyasına yazar."""
    if not isinstance(model, SUPPORTED_MODELS):
        raise TypeError(f"Desteklenmeyen model türü: {type(model).__name__}")
    path = Path(path)
    if path.suffix != ".pkl":
        raise ValueError("Model dosyası .pkl uzantılı olmalı")
    if not overwrite and (path.exists() or _meta_path(path).exists()):
        raise FileExistsError(f"Dosya zaten var: {path}")
    params = model.params
    meta = {
        "format": MODEL_FORMAT_VERSION,
        "model_id": model.model_id,
        "model_class": type(model).__name__,
        "model_version": params.get("version"),
        "feature_version": feature_version,
        "purpose": purpose,
        "sessions": sorted(sessions) if sessions else [],
        "params": params,
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
    _meta_path(path).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return path


def load_model(path: str | Path) -> LoadedModel:
    """Kendi ürettiğimiz model dosyasını okur (yanındaki .json zorunlu)."""
    path = Path(path)
    meta_path = _meta_path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Model dosyası yok: {path}")
    if not meta_path.is_file():
        raise FileNotFoundError(
            f"Sürüm bilgisi yok: {meta_path}. Yalnız save_model ile yazılmış dosyalar okunur."
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    fmt = meta.get("format")
    if fmt is None:
        # Deney çalıştırıcısının (#59 exp-0.1.0) ilk biçimi: format alanı yok.
        if "runner_version" not in meta or "model_id" not in meta:
            raise ValueError("Tanınmayan sürüm bilgisi: format ya da runner_version yok")
    elif fmt != MODEL_FORMAT_VERSION:
        raise ValueError(f"Bilinmeyen model dosyası biçimi: {fmt!r}")
    with path.open("rb") as f:
        model = pickle.load(f)  # noqa: S301 - yalnız kendi ürettiğimiz dosyalar
    if not isinstance(model, SUPPORTED_MODELS):
        raise TypeError(f"Dosyadaki nesne desteklenen bir model değil: {type(model).__name__}")
    expected = meta.get("model_class")
    if (expected is not None and type(model).__name__ != expected) or (
        meta.get("model_id") not in (None, model.model_id)
    ):
        raise TypeError("Dosyadaki nesne sürüm bilgisindeki model türüyle uyuşmuyor")
    meta.setdefault("purpose", PURPOSE_EXPERIMENT)
    meta.setdefault("model_version", model.params.get("version"))
    return LoadedModel(model=model, meta=meta)
