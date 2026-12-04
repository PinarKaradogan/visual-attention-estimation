"""P02 / yüz kaybı tanı tabloları testleri (P6-04, #61). Sayılar sonuç değildir."""

import csv
import dataclasses

import pytest

from visual_attention.experiments import diagnostics as diag
from visual_attention.experiments import load_dataset
from visual_attention.labeling import SessionType
from visual_attention.storage import FeatureStore
from visual_attention.synthetic import (
    FeatureStreamConfig,
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)

N_PERSONS = 6
PITCH_SHIFT = 40.0


@pytest.fixture(scope="module")
def outlier_dataset(tmp_path_factory):
    """Sentetik 6 kişi; sonuncunun baş pitch açısı +40° kaydırılmış (aykırı kişi)."""
    root = tmp_path_factory.mktemp("diag") / "local_data"
    feats, labels = root / "derived_features", root / "labels"
    labels.mkdir(parents=True)
    store = FeatureStore(feats)
    cfg = SyntheticConfig(stream=FeatureStreamConfig(fps=4.0))
    pids = synthetic_participants(N_PERSONS)
    for pid in pids:
        s = generate_synthetic_session(pid, SessionType.SCENARIO, config=cfg)
        records = s.features
        if pid == pids[-1]:
            records = [
                r
                if r.head_pitch_deg is None
                else dataclasses.replace(r, head_pitch_deg=r.head_pitch_deg + PITCH_SHIFT)
                for r in records
            ]
        store.write(records, meta={"nominal_fps": s.fps})
        with (labels / f"{s.session_id}_r1_A1.txt").open("w", encoding="utf-8") as f:
            for iv in s.label_intervals:
                f.write(f"{iv.start_ms}\t{iv.end_ms}\t{iv.label.value}\n")
    return root, pids[-1]


def test_robust_z_basic():
    rz = diag.robust_z(10.0, [1.0, 2.0, 3.0, 4.0, 5.0])
    assert rz["ref_median"] == 3.0 and rz["ref_iqr"] == 2.0
    assert rz["z"] == pytest.approx((10 - 3) / (2 / 1.349))
    assert diag.robust_z(1.0, [2.0, 2.0, 2.0])["z"] is None  # IQR 0 → tanımsız
    assert diag.robust_z(None, [1.0, 2.0])["z"] is None


def test_outlier_person_has_largest_abs_z(outlier_dataset):
    root, outlier = outlier_dataset
    sessions, _ = load_dataset(root / "derived_features", root / "labels")
    rows = diag.feature_shift(diag.person_medians(sessions))
    mz = diag.max_abs_z(rows)
    assert max(mz, key=mz.get) == outlier
    top = [r for r in diag.top_shifts(rows) if r["participant"] == outlier]
    assert top[0]["feature"] == "head_pitch_deg_mean"
    assert len(top) <= diag.TOP_K


def test_face_by_class_counts_valid_labelled_windows(outlier_dataset):
    root, _ = outlier_dataset
    sessions, _ = load_dataset(root / "derived_features", root / "labels")
    rows = diag.face_by_class(sessions)
    assert {r["train_label"] for r in rows} <= set(diag.CLASSES)
    for r in rows:
        assert 0.0 <= r["mean_face_ratio"] <= 1.0 and r["n_windows"] > 0
    n_mat = sum(
        1
        for s in sessions
        for w in s.windows
        if w.is_valid and w.train_label is not None and w.train_label.value == "MATERYAL"
        and w.face_detected_ratio is not None
    )  # fmt: skip
    assert sum(r["n_windows"] for r in rows if r["train_label"] == "MATERYAL") == n_mat


def _write_predictions(path):
    rows = [
        # model, oturum, saniye, referans, tahmin
        ("M1", "P901_SCENARIO", 0, "MATERYAL", "BELIRSIZ"),
        ("M1", "P901_SCENARIO", 1, "MATERYAL", "MATERYAL"),
        ("M1", "P901_SCENARIO", 2, "TELEFON", "TELEFON"),
        ("M1", "P901_SCENARIO", 3, "BELIRSIZ", "BELIRSIZ"),  # referans BELIRSIZ sayılmaz
        ("M0", "P901_SCENARIO", 0, "MATERYAL", "BELIRSIZ"),  # başka model
        ("M1", "P901_FREE", 0, "MATERYAL", "BELIRSIZ"),  # serbest oturum
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model_id", "session_id", "second", "reference", "predicted"])
        w.writerows(rows)


def test_belirsiz_by_class(tmp_path):
    p = tmp_path / "predictions.csv"
    _write_predictions(p)
    rows = {r["reference"]: r for r in diag.belirsiz_by_class(p)}
    assert set(rows) == {"MATERYAL", "TELEFON"}
    assert rows["MATERYAL"]["seconds"] == 2 and rows["MATERYAL"]["belirsiz_ratio"] == 0.5
    assert rows["TELEFON"]["belirsiz_seconds"] == 0


def test_cli_writes_tables(outlier_dataset, tmp_path):
    root, outlier = outlier_dataset
    run = tmp_path / "local_data" / "results" / "run"
    run.mkdir(parents=True)
    _write_predictions(run / "predictions.csv")
    rc = diag.main(
        [
            str(run),
            "--features",
            str(root / "derived_features"),
            "--labels",
            str(root / "labels"),
            "--focus",
            outlier,
        ]
    )
    assert rc == 0
    rep = run / "report"
    for name in (
        "diagnostics_face_by_class.csv",
        "diagnostics_feature_shift.csv",
        "diagnostics_feature_shift_top.csv",
        "diagnostics_belirsiz_by_class.csv",
        "diagnostics.md",
    ):
        assert (rep / name).exists(), name
    md = (rep / "diagnostics.md").read_text(encoding="utf-8")
    assert "nedensellik iddia etmez" in md
    assert f"{outlier} için |z| en büyük" in md and "head_pitch_deg_mean" in md
