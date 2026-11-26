"""Pencerelemenin sentetik oturumla uçtan uca sınanması (#35, sentetik veri #17).

SENTETİKTİR: sayılar sonuç değildir, yalnız pencerelemenin doğru çalıştığını sınar.
Beklenen değerler pencereleme kodundan değil, sentetik oturumun kendi gerçek davranış
çizelgesinden ve yüz kaybı kesitlerinden hesaplanır.
"""

from statistics import mean

import pytest

from visual_attention.core import Label, TrainLabel
from visual_attention.labeling import SessionType
from visual_attention.synthetic import SyntheticConfig, generate_synthetic_session
from visual_attention.windowing import build_windows

MAIN = (Label.MATERYAL, Label.TELEFON, Label.DIS_YON)


def windows_of(session):
    return build_windows(
        session.features,
        session.duration_ms,
        nominal_fps=session.fps,
        label_intervals=session.label_intervals,
    )


def overlap_ms(a_start, a_end, b_start, b_end):
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def frames_in(session, start, end):
    return [r for r in session.features if start <= r.timestamp_ms < end]


@pytest.fixture(scope="module")
def scen():
    return generate_synthetic_session("P901")


@pytest.fixture(scope="module")
def scen_windows(scen):
    return windows_of(scen)


@pytest.mark.parametrize("stype", [SessionType.SCENARIO, SessionType.FREE])
def test_grid_covers_whole_session(stype):
    s = generate_synthetic_session("P902", stype)
    w = windows_of(s)
    assert [x.start_ms for x in w] == list(range(0, s.duration_ms - 2000 + 1, 1000))
    assert all(x.end_ms - x.start_ms == 2000 for x in w)
    assert all(x.session_id == s.session_id for x in w)


def test_every_window_valid_with_frame_count_and_coverage(scen, scen_windows):
    # 15 FPS, %1 kare düşmesi: boş pencere olmamalı; kaplama 2 sn × 15 kareye göre.
    for x in scen_windows[::25]:
        n = len(frames_in(scen, x.start_ms, x.end_ms))
        assert x.is_valid
        assert x.available_frame_count == n
        assert x.coverage_ratio == pytest.approx(min(1.0, n / 30))
    assert min(x.coverage_ratio for x in scen_windows) > 0.8


def test_face_ratio_follows_dropout_spans(scen, scen_windows):
    spans = scen.face_dropouts
    assert spans  # varsayılan ayarda yüz kaybı kesitleri var
    touched = 0
    for x in scen_windows:
        frames = frames_in(scen, x.start_ms, x.end_ms)
        lost = sum(any(s <= r.timestamp_ms < e for s, e in spans) for r in frames)
        assert x.face_detected_ratio == pytest.approx(1 - lost / len(frames))
        if lost == len(frames):
            assert x.aggregates["head_pitch_deg_mean"] is None
        touched += lost > 0
    assert touched > 0


def test_train_label_from_synthetic_labels(scen, scen_windows):
    for x in scen_windows:
        covering = [
            iv for iv in scen.label_intervals if iv.start_ms <= x.start_ms and x.end_ms <= iv.end_ms
        ]
        if covering and covering[0].label in MAIN:
            assert x.train_label is TrainLabel(covering[0].label.value)
        belirsiz = sum(
            overlap_ms(x.start_ms, x.end_ms, iv.start_ms, iv.end_ms)
            for iv in scen.label_intervals
            if iv.label is Label.BELIRSIZ
        )
        if belirsiz >= 1000:
            assert x.train_label is TrainLabel.UNUSED
    assert TrainLabel.UNUSED in {x.train_label for x in scen_windows}


def test_noiseless_session_has_one_gecis_window_per_boundary():
    s = generate_synthetic_session("P903", config=SyntheticConfig.noiseless())
    labels = [x.train_label for x in windows_of(s)]
    assert labels.count(TrainLabel.GECIS) == len(s.scenario.blocks) - 1
    assert TrainLabel.UNUSED not in labels


def test_phone_ratio_separates_phone_from_material(scen, scen_windows):
    # Pencere tamamen tek bir gerçek davranışın içindeyse o davranışa göre gruplanır.
    by_label = {lab: [] for lab in MAIN}
    for x in scen_windows:
        for seg in scen.behavior:
            if seg.start_ms <= x.start_ms and x.end_ms <= seg.end_ms:
                by_label[seg.label].append(x.aggregates["phone_visible_ratio"])
                break
    assert by_label[Label.TELEFON] and by_label[Label.MATERYAL]
    assert mean(by_label[Label.TELEFON]) > mean(by_label[Label.MATERYAL]) + 0.5
