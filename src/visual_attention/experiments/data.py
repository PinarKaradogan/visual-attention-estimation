"""Gerçek veri setini yükleme: öznitelik CSV'leri + ELAN etiketleri → `SessionData` (P6-02, #59).

Eşleme: `local_data/derived_features/<feature_version>/<oturum>.csv` ile
`local_data/labels/<oturum>_r1_A*.txt|tsv`. Her oturum için tek r1 etiket dosyası olmalı
(her video tek kişi tarafından etiketlendi). Pilot P00 varsayılan olarak dışarıda bırakılır.

Oturum süresi: son karenin zaman damgası + bir kare aralığı ile etiketlerin en son bitişinin
büyüğü. Böylece video sonuna kadar uzanan etiket ve son kare aynı saniye ızgarasına girer.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from visual_attention.core.constants import WINDOW_MS
from visual_attention.core.labels import Label
from visual_attention.core.status import LabelValidity
from visual_attention.labeling import read_elan_tsv, second_references
from visual_attention.labeling.elan import parse_elan_filename
from visual_attention.methods import SessionData
from visual_attention.storage import DEFAULT_ROOT, FeatureStore
from visual_attention.windowing import build_windows

DEFAULT_LABELS = Path("local_data/labels")
LABEL_VERSION = "lbl-r1-2026-12"
PILOT_PARTICIPANTS = frozenset({"P00"})


@dataclass(frozen=True)
class SessionSource:
    session_id: str
    feature_version: str
    label_file: Path
    annotator_id: str
    duration_ms: int
    n_frames: int
    nominal_fps: float | None
    n_windows: int
    unlabeled_seconds: int
    label_warnings: tuple[str, ...] = field(default_factory=tuple)


def detect_feature_version(features_root: Path) -> str:
    versions = sorted(p.name for p in features_root.iterdir() if p.is_dir())
    if len(versions) != 1:
        raise ValueError(
            f"{features_root} altında tek feature_version bekleniyordu, bulunan: {versions}. "
            "--feature-version ile seçin."
        )
    return versions[0]


def find_label_files(labels_root: Path) -> dict[str, Path]:
    """Oturum → r1 etiket dosyası. Bir oturuma iki r1 dosyası varsa hata."""
    found: dict[str, Path] = {}
    for path in sorted(labels_root.glob("P*_r1_A*.*")):
        if path.suffix not in (".txt", ".tsv"):
            continue
        info = parse_elan_filename(path)
        if info.session_id in found:
            raise ValueError(
                f"{info.session_id} için birden fazla r1 etiket dosyası: "
                f"{found[info.session_id].name}, {path.name}"
            )
        found[info.session_id] = path
    return found


def _nominal_fps(store: FeatureStore, feature_version: str, session_id: str) -> float | None:
    try:
        meta = store.read_meta(feature_version, session_id)
    except FileNotFoundError:
        return None
    fps = meta.get("nominal_fps")
    return float(fps) if fps else None


def load_session(
    store: FeatureStore,
    feature_version: str,
    session_id: str,
    label_file: Path,
    *,
    window_ms: int = WINDOW_MS,
) -> tuple[SessionData, SessionSource]:
    records = store.read(feature_version, session_id)
    if not records:
        raise ValueError(f"{session_id}: öznitelik dosyası boş")
    fps = _nominal_fps(store, feature_version, session_id)
    elan = read_elan_tsv(label_file, LABEL_VERSION)
    if elan.info.session_id != session_id:
        raise ValueError(f"{label_file.name} başka oturuma ait: {elan.info.session_id}")

    frame_ms = math.ceil(1000 / fps) if fps else 34
    last_ts = max(r.timestamp_ms for r in records)
    label_end = max(iv.end_ms for iv in elan.intervals)
    duration_ms = max(last_ts + frame_ms, label_end)

    refs = second_references(elan.intervals, duration_ms)
    windows = tuple(
        build_windows(
            records,
            duration_ms,
            nominal_fps=fps,
            label_intervals=elan.intervals,
            window_ms=window_ms,
        )
    )
    data = SessionData(
        session_id=session_id,
        duration_ms=duration_ms,
        windows=windows,
        reference=tuple(Label(r.label) for r in refs),
    )
    source = SessionSource(
        session_id=session_id,
        feature_version=feature_version,
        label_file=label_file,
        annotator_id=elan.info.annotator_id,
        duration_ms=duration_ms,
        n_frames=len(records),
        nominal_fps=fps,
        n_windows=len(windows),
        unlabeled_seconds=sum(r.validity is LabelValidity.UNLABELED for r in refs),
        label_warnings=elan.warnings,
    )
    return data, source


def load_dataset(
    features_root: Path = DEFAULT_ROOT,
    labels_root: Path = DEFAULT_LABELS,
    *,
    feature_version: str | None = None,
    exclude: frozenset[str] = PILOT_PARTICIPANTS,
    window_ms: int = WINDOW_MS,
) -> tuple[list[SessionData], list[SessionSource]]:
    """Öznitelik ve etiketi birlikte olan bütün oturumları yükler; eksikleri açıkça bildirir.

    `window_ms` yalnız pencere uzunluğu duyarlılığı (#61) için değiştirilir.
    """
    store = FeatureStore(features_root)
    version = feature_version or detect_feature_version(Path(features_root))
    feature_sessions = {
        p.stem for p in (Path(features_root) / version).glob("P*.csv")
    }
    labels = find_label_files(Path(labels_root))

    def keep(sid: str) -> bool:
        return sid.partition("_")[0] not in exclude

    feature_sessions = {s for s in feature_sessions if keep(s)}
    label_sessions = {s for s in labels if keep(s)}
    missing_labels = sorted(feature_sessions - label_sessions)
    missing_features = sorted(label_sessions - feature_sessions)
    if missing_labels or missing_features:
        raise ValueError(
            "Öznitelik ve etiket eşleşmiyor. Etiketi olmayan: "
            f"{missing_labels or '-'}; özniteliği olmayan: {missing_features or '-'}"
        )

    sessions, sources = [], []
    for sid in sorted(feature_sessions):
        data, src = load_session(store, version, sid, labels[sid], window_ms=window_ms)
        sessions.append(data)
        sources.append(src)
    return sessions, sources


def sources_json(sources: list[SessionSource]) -> str:
    rows = [
        {
            **{k: v for k, v in s.__dict__.items() if k not in ("label_file", "label_warnings")},
            "label_file": s.label_file.name,
            "label_warning_count": len(s.label_warnings),
        }
        for s in sources
    ]
    return json.dumps(rows, ensure_ascii=False, indent=2)
