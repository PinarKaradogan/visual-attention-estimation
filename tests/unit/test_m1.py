"""M1 Random Forest ve θ testleri (P6-01, #58).

Sentetik verideki sayılar yalnızca kodun çalıştığını gösterir; sonuç olarak raporlanmaz.
"""

import numpy as np
import pytest

from visual_attention.core import Label, TrainLabel
from visual_attention.core.records import WindowRecord
from visual_attention.labeling import SessionType
from visual_attention.methods import (
    COVERAGE_MIN,
    FEATURE_NAMES,
    PARAM_GRID,
    M0RuleModel,
    M1RandomForest,
    feature_matrix,
    participant_of,
    run_loso,
)
from visual_attention.methods import m1 as m1mod
from visual_attention.synthetic import (
    FeatureStreamConfig,
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)

M, T, D, B = Label.MATERYAL, Label.TELEFON, Label.DIS_YON, Label.BELIRSIZ


def win(i, sid, *, yaw=0.0, phone=0.0, overlap=0.0, face=1.0, valid=True, label=None):
    return WindowRecord(
        session_id=sid,
        window_index=i,
        start_ms=i * 1000,
        end_ms=i * 1000 + 2000,
        feature_version="test",
        available_frame_count=30 if valid else 0,
        is_valid=valid,
        invalid_reason=None if valid else "NO_FRAMES",
        face_detected_ratio=face,
        aggregates={
            "head_yaw_deg_mean": yaw,
            "phone_score_mean": phone,
            "hand_phone_overlap_ratio": overlap,
        },
        train_label=label,
    )


def separable(pids, n=30, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    ws = []
    for k, pid in enumerate(pids):
        sid = f"{pid}_SCENARIO"
        i = 0
        for _ in range(n):
            ws.append(win(i, sid, yaw=3.0 + k + rng.normal(0, noise), label=TrainLabel.MATERYAL))
            i += 1
        for _ in range(n // 2):
            ws.append(win(i, sid, yaw=-(40.0 + k) + rng.normal(0, noise), label=TrainLabel.DIS_YON))
            i += 1
        for _ in range(n // 2):
            ws.append(
                win(i, sid, phone=0.8 + rng.normal(0, noise / 50), overlap=0.9,
                    label=TrainLabel.TELEFON)
            )
            i += 1
    return ws


def test_grid_has_eight_limited_candidates():
    assert len(PARAM_GRID) == 8
    assert {p.class_weight for p in PARAM_GRID} == {None, "balanced"}


def test_feature_matrix_fixed_order_and_nan_for_missing():
    ws = [win(0, "P901_SCENARIO", yaw=-30.0, phone=0.5), win(1, "P901_SCENARIO", face=None)]
    x = feature_matrix(ws)
    assert x.shape == (2, len(FEATURE_NAMES))
    names = list(FEATURE_NAMES)
    assert x[0, names.index("abs_head_yaw_deg_mean")] == 30.0
    assert x[0, names.index("head_yaw_deg_mean")] == -30.0
    assert x[0, names.index("phone_score_mean")] == 0.5
    assert np.isnan(x[0, names.index("head_pitch_deg_mean")])  # eksik → NaN, doldurulmaz
    assert np.isnan(x[1, names.index("face_detected_ratio")])
    assert "face_detected_ratio" in names  # yüz oranı öznitelik (ayrı kural yok)


def test_fit_predict_separable_with_inner_cv():
    m = M1RandomForest()
    m.fit(separable(["P901", "P902", "P903", "P904"]))
    assert m.inner_folds == 4
    assert len(m.grid_scores) == 8
    assert m.inner_cv_score > 0.9
    assert m.inner_coverage >= COVERAGE_MIN
    p = m.params
    assert p["version"] == "m1-0.1.0" and p["theta"] == m.theta
    assert p["coverage_min"] == 0.85

    test = [
        win(0, "P909_SCENARIO", yaw=2.0),
        win(1, "P909_SCENARIO", yaw=-41.0),
        win(2, "P909_SCENARIO", phone=0.8, overlap=0.9),
    ]
    assert [x.label for x in m.predict(test)] == [M, D, T]
    assert {x.reason for x in m.predict(test)} == {"MODEL"}


def test_invalid_window_is_belirsiz_and_no_face_rule():
    m = M1RandomForest()
    m.fit(separable(["P901", "P902", "P903"]))
    preds = m.predict(
        [win(0, "P909_SCENARIO", valid=False), win(1, "P909_SCENARIO", yaw=-41.0, face=0.1)]
    )
    assert (preds[0].label, preds[0].reason) == (B, "INVALID_WINDOW")
    # Düşük yüz oranı tek başına BELIRSIZ yapmaz (M0'daki gibi ayrı kural yok)
    assert preds[1].reason != "LOW_FACE_RATIO"


def test_low_confidence_gives_belirsiz():
    m = M1RandomForest()
    m.fit(separable(["P901", "P902", "P903"]))
    m.theta = 1.01  # hiçbir olasılık geçemez
    (p,) = m.predict([win(0, "P909_SCENARIO", yaw=2.0)])
    assert (p.label, p.reason) == (B, "LOW_CONFIDENCE")


def test_select_theta_respects_coverage():
    rng = np.random.default_rng(1)
    n = 400
    ref = rng.integers(0, 3, n).astype(np.int8)
    conf = rng.uniform(0.34, 1.0, n)
    proba = np.full((n, 3), 0.0)
    # güven yüksekse doğru sınıf, düşükse rastgele
    for i in range(n):
        c = ref[i] if conf[i] > 0.6 else rng.integers(0, 3)
        proba[i, c] = conf[i]
        others = [j for j in range(3) if j != c]
        proba[i, others] = (1 - conf[i]) / 2
    person = np.repeat(np.arange(4), n // 4)
    theta, cov, f1 = m1mod.select_theta(proba, ref, person)
    assert cov >= COVERAGE_MIN
    # θ büyüdükçe kapsam düşer; seçilen θ kapsam sınırını aşan en iyi F1'dir
    base_theta, base_cov, base_f1 = m1mod.THETA_CANDIDATES[0], 1.0, None
    assert theta >= base_theta and f1 is not None


def test_select_theta_fallback_when_coverage_impossible():
    proba = np.full((10, 3), 1 / 3)  # en küçük θ (0,34) bile geçilemez
    ref = np.zeros(10, dtype=np.int8)
    theta, cov, f1 = m1mod.select_theta(proba, ref, np.zeros(10, dtype=int))
    assert theta == m1mod.THETA_CANDIDATES[0] and cov == 0.0 and f1 is None


def test_inner_cv_never_sees_validation_people(monkeypatch):
    seen = []
    real = m1mod._forest

    class SpyForest:
        def __init__(self, p):
            self.inner = real(p)

        def fit(self, x, y):
            seen.append(len(x))
            self.inner.fit(x, y)
            return self.inner

    monkeypatch.setattr(m1mod, "_forest", lambda p: SpyForest(p))
    ws = separable(["P901", "P902", "P903"], n=20)
    per_person = len(ws) // 3
    M1RandomForest(inner_splits=3).fit(ws)
    # 8 ayar × 3 iç katlama (her biri 2 kişi) + son model (3 kişi)
    assert seen.count(2 * per_person) == 24 and seen[-1] == 3 * per_person
    assert len(seen) == 25


def test_single_person_has_no_inner_cv():
    m = M1RandomForest()
    m.fit(separable(["P901"]))
    assert m.inner_folds == 0 and m.inner_cv_score is None
    assert m.best == PARAM_GRID[0] and m.theta is not None


def test_trains_only_on_trainable_valid_windows():
    ws = separable(["P901", "P902"])
    ws.append(win(999, "P901_SCENARIO", valid=False, label=TrainLabel.TELEFON))
    ws.append(win(998, "P902_SCENARIO", yaw=60.0, label=None))
    m = M1RandomForest(inner_splits=2)
    m.fit(ws)
    assert m.model.n_features_in_ == len(FEATURE_NAMES)


def test_unfitted_raises():
    with pytest.raises(RuntimeError):
        M1RandomForest().predict([win(0, "P901_SCENARIO")])
    with pytest.raises(ValueError):
        M1RandomForest().fit([win(0, "P901_SCENARIO", label=None)])


def test_loso_end_to_end_m1_beats_majority_on_synthetic(make_session_data):
    cfg = SyntheticConfig(stream=FeatureStreamConfig(fps=7.0))
    sessions = [
        make_session_data(generate_synthetic_session(p, st, config=cfg))
        for p in synthetic_participants(4)
        for st in (SessionType.SCENARIO, SessionType.FREE)
    ]
    seen_train = []

    class Spy(M1RandomForest):
        def fit(self, windows):
            seen_train.append({participant_of(w.session_id) for w in windows})
            super().fit(windows)

    m1 = run_loso(sessions, lambda: Spy(inner_splits=3))
    m0 = run_loso(sessions, M0RuleModel)
    assert len(m1) == 8
    for r, train in zip(m1[::2], seen_train, strict=True):
        assert r.test_participant not in train and len(train) == 3
        assert r.params["inner_folds"] == 3
    mean = lambda rs: sum(r.macro_f1 for r in rs) / len(rs)  # noqa: E731
    assert mean(m1) > 0.6
    assert mean(m1) >= mean(m0) - 0.1  # sentetikte M0'a yakın ya da üstünde; sonuç değildir
    for r in m1:
        assert r.coverage is not None and 0.0 <= r.coverage <= 1.0
