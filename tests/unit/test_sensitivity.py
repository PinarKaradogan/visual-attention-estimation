"""Grup çıkarma ve duyarlılık analizleri testleri (P6-04, #61).

Sentetik veriyle yalnızca kodun doğru çalıştığı denetlenir; sayılar sonuç değildir.
"""

import csv
import json

import numpy as np
import pytest

from visual_attention.core import Label, Prediction
from visual_attention.experiments import load_dataset
from visual_attention.experiments import run as runmod
from visual_attention.experiments import sensitivity as sens
from visual_attention.labeling import SessionType
from visual_attention.methods import M1RandomForest
from visual_attention.methods.evaluate import evaluate_session
from visual_attention.methods.m1 import FEATURE_NAMES
from visual_attention.storage import FeatureStore
from visual_attention.synthetic import (
    FeatureStreamConfig,
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)
from visual_attention.timeline import DecisionReason, resolve_timeline

M, T, D, B = Label.MATERYAL, Label.TELEFON, Label.DIS_YON, Label.BELIRSIZ


@pytest.fixture(scope="module")
def dataset_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("sens") / "local_data"
    feats, labels = root / "derived_features", root / "labels"
    labels.mkdir(parents=True)
    store = FeatureStore(feats)
    cfg = SyntheticConfig(stream=FeatureStreamConfig(fps=6.0))
    for pid in synthetic_participants(3):
        for st in (SessionType.SCENARIO, SessionType.FREE):
            s = generate_synthetic_session(pid, st, config=cfg)
            store.write(s.features, meta={"nominal_fps": s.fps})
            with (labels / f"{s.session_id}_r1_A1.txt").open("w", encoding="utf-8") as f:
                for iv in s.label_intervals:
                    f.write(f"{iv.start_ms}\t{iv.end_ms}\t{iv.label.value}\n")
    return root


# --------------------------------------------------------------------------- gruplar


def test_feature_groups_cover_every_m1_column():
    grouped = {c for cols in sens.FEATURE_GROUPS.values() for c in cols}
    assert grouped == set(FEATURE_NAMES)
    for cols in sens.FEATURE_GROUPS.values():
        assert len(cols) == len(set(cols))


def test_hand_phone_columns_dropped_with_both_detectors():
    for col in ("hand_phone_distance_norm_mean", "hand_phone_overlap_ratio"):
        assert col in sens.FEATURE_GROUPS["hand"]
        assert col in sens.FEATURE_GROUPS["phone"]
        assert col not in sens.FEATURE_GROUPS["head_eye"]
    assert "face_detected_ratio" in sens.FEATURE_GROUPS["head_eye"]
    assert "phone_visible_ratio" in sens.FEATURE_GROUPS["phone"]


# --------------------------------------------------------------------------- M1


def test_m1_rejects_unknown_or_all_features():
    with pytest.raises(ValueError, match="Bilinmeyen"):
        M1RandomForest(drop_features=["yok"])
    with pytest.raises(ValueError, match="Bütün"):
        M1RandomForest(drop_features=FEATURE_NAMES)


def test_m1_default_params_unchanged_and_drop_recorded(dataset_dir):
    sessions, _ = load_dataset(dataset_dir / "derived_features", dataset_dir / "labels")
    train = [w for s in sessions[2:] for w in s.windows]

    full = M1RandomForest(inner_splits=2)
    full.fit(train)
    assert "drop_features" not in full.params  # ana analizin fold_params.json'u aynı kalır
    assert full.params["n_features"] == len(FEATURE_NAMES)

    cols = sens.FEATURE_GROUPS["phone"]
    ablated = M1RandomForest(inner_splits=2, drop_features=cols)
    ablated.fit(train)
    assert ablated.params["drop_features"] == sorted(cols)
    assert ablated.params["n_features"] == len(FEATURE_NAMES) - len(cols)
    assert set(ablated.feature_importances()).isdisjoint(cols)
    assert len(ablated.predict(sessions[0].windows)) == len(sessions[0].windows)


def test_m1_drop_nothing_equals_default(dataset_dir):
    sessions, _ = load_dataset(dataset_dir / "derived_features", dataset_dir / "labels")
    train = [w for s in sessions[2:] for w in s.windows]
    a, b = M1RandomForest(inner_splits=2), M1RandomForest(inner_splits=2, drop_features=())
    a.fit(train)
    b.fit(train)
    assert a.params == b.params
    # Paralel ağaç toplamı son basamakta oynayabilir (n_jobs=-1); kararlar aynı olmalı
    pa, pb = a.predict_proba(sessions[0].windows), b.predict_proba(sessions[0].windows)
    assert np.allclose(pa, pb, rtol=0, atol=1e-12)
    assert [p.label for p in a.predict(sessions[0].windows)] == [
        p.label for p in b.predict(sessions[0].windows)
    ]


def test_old_pickled_m1_without_drop_field_still_predicts(dataset_dir):
    sessions, _ = load_dataset(dataset_dir / "derived_features", dataset_dir / "labels")
    m = M1RandomForest(inner_splits=2)
    m.fit([w for s in sessions[2:] for w in s.windows])
    del m.drop_features  # #61'den önce kaydedilmiş model
    assert len(m.predict(sessions[0].windows)) == len(sessions[0].windows)
    assert "drop_features" not in m.params


# --------------------------------------------------------------------------- 3 sn pencere


def windows3(labels, session_id="S01", model_id="M0"):
    """i. eleman [i*1000, i*1000+3000) penceresinin tahmini."""
    return [
        Prediction(session_id, i, i * 1000, i * 1000 + 3000, model_id, lab)
        for i, lab in enumerate(labels)
    ]


def test_resolver_3s_one_decision_per_second_with_bootstrap():
    out = resolve_timeline(windows3([T, M, D]), session_duration_ms=5000, window_ms=3000)
    assert [d.label for d in out] == [T, T, T, M, D]
    assert [d.reason for d in out[:3]] == [
        DecisionReason.BOOTSTRAP,
        DecisionReason.BOOTSTRAP,
        DecisionReason.WINDOW,
    ]
    assert [d.second_start_ms for d in out] == [0, 1000, 2000, 3000, 4000]


def test_resolver_3s_no_bootstrap_from_belirsiz():
    out = resolve_timeline(windows3([B, M]), session_duration_ms=4000, window_ms=3000)
    assert [d.label for d in out] == [B, B, B, M]
    assert out[0].reason == DecisionReason.UNCOVERED


def test_resolver_rejects_wrong_length_and_bad_window():
    with pytest.raises(ValueError, match="2000 ms"):
        resolve_timeline(windows3([M]), session_duration_ms=3000)
    with pytest.raises(ValueError, match="katı"):
        resolve_timeline([], session_duration_ms=3000, window_ms=2500)


def test_3s_windows_evaluate_to_reference_length(dataset_dir):
    sessions, _ = load_dataset(
        dataset_dir / "derived_features", dataset_dir / "labels", window_ms=3000
    )
    s = sessions[0]
    assert {w.end_ms - w.start_ms for w in s.windows} == {3000}
    m = M1RandomForest(inner_splits=2)
    m.fit([w for x in sessions[2:] for w in x.windows])
    assert len(evaluate_session(m, s)) == len(s.reference)


# --------------------------------------------------------------------------- kesinti eşiği


def test_gap_threshold_recounts_reference_and_prediction():
    ref = [M] + [T] * 2 + [M] + [T] * 4 + [M] + [D] * 6 + [M]
    pred = list(ref)
    rows = sens.gap_rows({("M1", "P901_SCENARIO"): (ref, pred)})
    by_t = {r["threshold_s"]: r for r in rows}
    assert {t: by_t[t]["ref_interruptions"] for t in (2, 3, 5)} == {2: 3, 3: 2, 5: 1}
    assert all(r["event_f1"] == 1.0 for r in rows)
    assert by_t[3]["session_type"] == "SCENARIO" and by_t[3]["test_participant"] == "P901"


# --------------------------------------------------------------------------- uçtan uca


def test_cli_end_to_end(dataset_dir, tmp_path):
    results = tmp_path / "local_data" / "results"
    feats, labels = dataset_dir / "derived_features", dataset_dir / "labels"
    assert (
        runmod.main(["--features", str(feats), "--labels", str(labels), "--results", str(results)])
        == 0
    )
    (main_run,) = list(results.iterdir())
    before = {p.name: p.read_bytes() for p in main_run.iterdir()}

    out = tmp_path / "local_data" / "results" / "sens"
    rc = sens.main(
        [str(main_run), "--features", str(feats), "--labels", str(labels), "--out", str(out)]
    )
    assert rc == 0
    # Ana çalıştırma değişmez
    assert {p.name: p.read_bytes() for p in main_run.iterdir()} == before

    for name in (
        "ablation_sessions.csv",
        "gap_sessions.csv",
        "window_sessions.csv",
        "summary.json",
        "summary.md",
        "run.json",
    ):
        assert (out / name).exists(), name
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert {s["variant"] for s in summary["ablation"]} == {"-head_eye", "-hand", "-phone"}
    assert {s["model_id"] for s in summary["window"]} == {"MAJORITY", "M0", "M1"}
    assert {g["threshold_s"] for g in summary["gap"]} == {2, 3, 5}
    with (out / "ablation_sessions.csv").open(encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 3 * 6
    md = (out / "summary.md").read_text(encoding="utf-8")
    assert "Grup çıkarma" in md and "Kesinti eşiği" in md and "3 sn" in md


def test_cli_rejects_data_that_does_not_match_main_run(dataset_dir, tmp_path):
    results = tmp_path / "local_data" / "results"
    feats, labels = dataset_dir / "derived_features", dataset_dir / "labels"
    run_dir = results / "fake"
    run_dir.mkdir(parents=True)
    row = dict.fromkeys(runmod.RESULT_COLUMNS, "0")
    row.update(
        model_id="M1", test_participant="P999", session_id="P999_SCENARIO", session_type="SCENARIO"
    )
    with (run_dir / "session_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=runmod.RESULT_COLUMNS)
        w.writeheader()
        w.writerow(row)
    with pytest.raises(ValueError, match="aynı oturumları"):
        sens.main(
            [
                str(run_dir),
                "--features",
                str(feats),
                "--labels",
                str(labels),
                "--out",
                str(results / "s"),
                "--parts",
                "window",
            ]
        )
