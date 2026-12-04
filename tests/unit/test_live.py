"""Canlı prototip testleri (P6-05, #62).

Kamera ve MediaPipe yoktur: kareler `FakeVideoSource`'tan, öznitelikler sentetik oturumdan
ya da sahte bileşenlerden, zaman sahte saatten gelir. Hiçbir test görüntü dosyası yazmaz.
"""

import json
import pickle

import pytest

from visual_attention.capture import FakeVideoSource
from visual_attention.core import SECOND_MS, FaceStatus, HandStatus, Label, PhoneStatus
from visual_attention.features import FaceFeatures, HandFeatures, PhoneFeatures
from visual_attention.features.extractor import FeatureExtractor
from visual_attention.labeling import SessionType
from visual_attention.live import LivePipeline, describe, dev_model
from visual_attention.live import __main__ as cli
from visual_attention.methods import (
    PARAM_GRID,
    PURPOSE_DEV_SYNTHETIC,
    M0RuleModel,
    M0Thresholds,
    M1RandomForest,
    load_model,
    save_model,
)
from visual_attention.synthetic import SyntheticConfig, generate_synthetic_session
from visual_attention.timeline import resolve_timeline
from visual_attention.windowing import build_window, build_windows

DURATION_MS = 30_000
FPS = 15.0


@pytest.fixture(scope="module")
def session():
    return generate_synthetic_session(
        "P901", SessionType.SCENARIO, config=SyntheticConfig.noiseless(fps=FPS)
    )


@pytest.fixture(scope="module")
def records(session):
    return [r for r in session.features if r.timestamp_ms < DURATION_MS]


class FakeClock:
    """Her çağrıda `step` sn ilerleyen saat."""

    def __init__(self, step=0.001):
        self.t = 100.0
        self.step = step

    def __call__(self):
        self.t += self.step
        return self.t


class ReplayExtractor:
    """Kare zamanına göre sentetik oturumun kaydını döndüren sahte çıkarıcı."""

    feature_version = "synthetic-replay"

    def __init__(self, records):
        self.by_ts = {r.timestamp_ms: r for r in records}
        self.phone_calls = []

    def extract(self, frame, *, phone_now=True):
        self.phone_calls.append(phone_now)
        return self.by_ts.get(frame.timestamp_ms)


class FakeComponent:
    """MediaPipe yerine sabit çıktı veren bileşen; çağrıları kaydeder."""

    def __init__(self, output):
        self.output = output
        self.calls = []

    def open(self):
        pass

    def close(self):
        pass

    def extract(self, frame, *extra):
        self.calls.append((frame.timestamp_ms, *extra))
        return self.output


def make_extractor():
    face = FaceFeatures(face_status=FaceStatus.VALID, head_yaw_deg=5.0)
    phone = PhoneFeatures(
        phone_status=PhoneStatus.VISIBLE,
        phone_score=0.8,
        phone_box_x=0.4,
        phone_box_y=0.5,
        phone_box_w=0.1,
        phone_box_h=0.2,
    )
    hand = HandFeatures(hand_status=HandStatus.VALID, hand_count=1, hand_phone_overlap=True)
    return FeatureExtractor(
        face=FakeComponent(face), phone=FakeComponent(phone), hand=FakeComponent(hand)
    )


def m0():
    return M0RuleModel(thresholds=M0Thresholds(yaw_deg=20.0, phone_score=0.5, overlap_ratio=0.5))


def source_for(records, **kw):
    return FakeVideoSource("P901_SCENARIO", [r.timestamp_ms for r in records], **kw)


def run(records, model=None, **kw):
    pipe = LivePipeline(
        ReplayExtractor(records), model or m0(), "P901_SCENARIO", clock=FakeClock(), **kw
    )
    seconds = []
    for frame in source_for(records):
        seconds += pipe.feed(frame)
    return pipe, seconds


# --- Ortak pencere kodu ----------------------------------------------------------------


def test_live_windows_equal_offline_build_windows(records):
    _, seconds = run(records)
    offline = build_windows(records, DURATION_MS, nominal_fps=None)
    # Son kare 30. saniyeden önce; canlıda 29 sn'de biten pencere son karede henüz kapanmaz.
    assert len(seconds) == len(offline) - 1
    for live, off in zip(seconds, offline, strict=False):
        assert live.window.start_ms == off.start_ms and live.window.end_ms == off.end_ms
        assert live.window.window_index == off.window_index
        assert live.window.available_frame_count == off.available_frame_count
        assert live.window.face_detected_ratio == off.face_detected_ratio
        assert dict(live.window.aggregates) == dict(off.aggregates)


def test_build_window_rejects_empty_interval():
    with pytest.raises(ValueError):
        build_window([], 1000, 1000, session_id="S", feature_version="v", window_index=0)


# --- Saniye kararları = resolve_timeline -----------------------------------------------


def test_live_decisions_match_offline_resolver(records):
    pipe, seconds = run(records)
    result = pipe.finish()
    offline_preds = m0().predict(build_windows(records, DURATION_MS))[: len(seconds)]
    assert [p.label for p in result.predictions] == [p.label for p in offline_preds]
    offline = resolve_timeline(offline_preds, offline_preds[-1].end_ms)
    assert [d.label for d in result.decisions] == [d.label for d in offline]
    # Her canlı satır, kendi saniyesinin nihai kararıdır (resolver kuralı 2)
    by_sec = {d.second_start_ms: d.label for d in result.decisions}
    assert all(by_sec[s.second_start_ms] is s.prediction.label for s in seconds)
    assert result.summary.total_seconds == len(result.decisions)


def test_windows_emitted_once_per_second_in_order(records):
    _, seconds = run(records)
    ends = [s.prediction.end_ms for s in seconds]
    assert ends == list(range(2000, 2000 + SECOND_MS * len(ends), SECOND_MS))


def test_frame_gap_emits_empty_windows_as_belirsiz(records):
    # 10–15 sn arası kare yok (ör. kamera takıldı): pencereler boş → BELIRSIZ, atlanmaz
    gappy = [r for r in records if not 10_000 <= r.timestamp_ms < 15_000]
    _, seconds = run(gappy)
    empty = [s for s in seconds if s.frames_in_window == 0]
    assert [s.window.start_ms for s in empty] == [10_000, 11_000, 12_000, 13_000]
    assert all(s.prediction.label is Label.BELIRSIZ for s in empty)


def test_read_errors_are_skipped_without_breaking_timeline(records):
    pipe = LivePipeline(ReplayExtractor(records), m0(), "P901_SCENARIO", clock=FakeClock())
    src = source_for(records, read_error_indices=range(0, len(records), 7))
    for frame in src:
        pipe.feed(frame)
    result = pipe.finish()
    assert result.stats["frames_ok"] < len(records)
    assert len(result.decisions) == result.predictions[-1].end_ms // SECOND_MS


# --- Ölçümler (H5) ---------------------------------------------------------------------


def test_stats_report_h5_measurements(records):
    pipe, seconds = run(records)
    stats = pipe.finish().stats
    for key in ("processed_fps", "proc_ms_median", "delay_ms_median", "delay_ms_max"):
        assert stats[key] is not None and stats[key] >= 0
    assert stats["face_ratio"] == pytest.approx(1.0)  # gürültüsüz oturumda yüz kaybı yok
    assert 0.0 <= stats["belirsiz_ratio"] <= 1.0
    assert stats["phone_every"] == 1
    assert all(s.processed_fps == pytest.approx(s.frames_in_window / 2) for s in seconds)
    assert "FPS" in describe(seconds[0])


def test_short_session_has_no_decisions(records):
    pipe, seconds = run([r for r in records if r.timestamp_ms < 1500])
    result = pipe.finish()
    assert seconds == [] and result.decisions == () and result.summary is None


# --- B planı: telefon her N karede ------------------------------------------------------


def test_phone_every_default_searches_every_frame(records):
    pipe, _ = run(records)
    assert all(pipe.extractor.phone_calls)


def test_phone_every_three_marks_skipped_frames_not_evaluated():
    extractor = make_extractor()
    pipe = LivePipeline(extractor, m0(), "S1", phone_every=3, clock=FakeClock())
    for frame in FakeVideoSource.regular("S1", 9, fps=10):
        pipe.feed(frame)
    phone_ts = [c[0] for c in extractor.phone.calls]
    assert phone_ts == [0, 300, 600]
    # Atlanan karede el bileşenine telefon verilmez (önceki kutu taşınmaz); gerçek el
    # bileşeni bu durumda el–telefon alanlarını boş bırakır (hand_phone_relation).
    hand_phone_args = [c[1] for c in extractor.hand.calls]
    assert [a is None for a in hand_phone_args] == [False, True, True] * 3
    frame = next(iter(FakeVideoSource.regular("S1", 1)))
    rec = extractor.extract(frame, phone_now=False)
    assert rec.phone_status is PhoneStatus.NOT_EVALUATED
    assert rec.phone_score is None and not rec.validity_flags.phone_features_valid


def test_phone_every_must_be_positive(records):
    with pytest.raises(ValueError):
        LivePipeline(ReplayExtractor(records), m0(), "S", phone_every=0)


# --- Oturum döngüsü, Ctrl+C, günlük ---------------------------------------------------


def test_run_session_stops_at_time_limit(records):
    pipe = LivePipeline(ReplayExtractor(records), m0(), "P901_SCENARIO", clock=FakeClock())
    result, interrupted = cli.run_session(source_for(records), pipe, max_seconds=10)
    assert not interrupted
    assert result.predictions[-1].end_ms == 10_000


def test_ctrl_c_still_produces_summary(records):
    def frames():
        for i, f in enumerate(source_for(records)):
            if i == 200:
                raise KeyboardInterrupt
            yield f

    seen = []
    pipe = LivePipeline(ReplayExtractor(records), m0(), "P901_SCENARIO", clock=FakeClock())
    result, interrupted = cli.run_session(frames(), pipe, on_second=seen.append)
    assert interrupted
    assert len(seen) == len(result.predictions) > 0
    d = cli.summary_dict(result, interrupted=True, model_meta={"model_id": "M0"})
    assert d["summary"]["total_seconds"] == len(result.decisions)
    assert "Kesinti sayısı" in cli.format_summary(d)
    row = cli.csv_row(seen[0])
    assert set(row) == set(cli.CSV_COLUMNS)


def test_pipeline_writes_no_files(records, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pipe, _ = run(records)
    pipe.finish()
    assert list(tmp_path.iterdir()) == []


# --- Model dosyası ---------------------------------------------------------------------


def test_save_and_load_m0_round_trip(tmp_path):
    path = save_model(m0(), tmp_path / "m0.pkl", feature_version="fv-1", sessions=["P02", "P01"])
    loaded = load_model(path)
    assert isinstance(loaded.model, M0RuleModel)
    assert loaded.model.thresholds == m0().thresholds
    assert loaded.meta["feature_version"] == "fv-1"
    assert loaded.meta["sessions"] == ["P01", "P02"]
    assert loaded.meta["model_version"] == "m0-0.2.0"
    assert not loaded.is_development


def test_save_and_load_m1_round_trip(tmp_path, records):
    s = generate_synthetic_session("P902", config=SyntheticConfig.noiseless(fps=FPS))
    windows = build_windows(records, DURATION_MS, label_intervals=None)
    train = build_windows(
        [r for r in s.features if r.timestamp_ms < 120_000], 120_000,
        label_intervals=s.label_intervals,
    )  # fmt: skip
    model = M1RandomForest(grid=PARAM_GRID[:1])
    model.fit(train)
    loaded = load_model(save_model(model, tmp_path / "m1.pkl", feature_version="fv"))
    assert [p.label for p in loaded.model.predict(windows)] == [
        p.label for p in model.predict(windows)
    ]
    assert loaded.meta["params"]["theta"] == model.theta


def test_save_rejects_existing_file_and_wrong_type(tmp_path):
    path = save_model(m0(), tmp_path / "m.pkl", feature_version="fv")
    with pytest.raises(FileExistsError):
        save_model(m0(), path, feature_version="fv")
    save_model(m0(), path, feature_version="fv", overwrite=True)
    with pytest.raises(TypeError):
        save_model({"not": "a model"}, tmp_path / "x.pkl", feature_version="fv")
    with pytest.raises(ValueError):
        save_model(m0(), tmp_path / "m.joblib", feature_version="fv")


def test_load_rejects_missing_meta_or_foreign_object(tmp_path):
    bare = tmp_path / "bare.pkl"
    bare.write_bytes(pickle.dumps(m0()))
    with pytest.raises(FileNotFoundError):
        load_model(bare)
    path = save_model(m0(), tmp_path / "ok.pkl", feature_version="fv")
    path.write_bytes(pickle.dumps({"not": "a model"}))
    with pytest.raises(TypeError):
        load_model(path)
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    meta["format"] = "other"
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError):
        load_model(path)


def test_load_reads_experiment_runner_format(tmp_path):
    # #59 save_final_model biçimi: format/model_class/purpose alanları yok
    path = tmp_path / "m1-0.1.0_20261203-094039.pkl"
    path.write_bytes(pickle.dumps(m0()))
    meta = {"model_id": "M0", "params": {}, "feature_version": "fv", "runner_version": "exp-0.1.0"}
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    loaded = load_model(path)
    assert isinstance(loaded.model, M0RuleModel)
    assert loaded.meta["purpose"] == "experiment" and not loaded.is_development
    assert loaded.meta["model_version"] == "m0-0.2.0"
    meta["model_id"] = "M1"  # nesneyle uyuşmayan kimlik reddedilir
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(TypeError):
        load_model(path)
    del meta["runner_version"]  # ne format ne runner_version: tanınmaz
    path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError):
        load_model(path)


def test_dev_model_is_marked_development(tmp_path):
    out = tmp_path / "dev_m0.pkl"
    assert dev_model.main(["--model", "m0", "--participants", "2", "--out", str(out)]) == 0
    loaded = load_model(out)
    assert loaded.is_development
    assert loaded.meta["purpose"] == PURPOSE_DEV_SYNTHETIC
    assert all(s.startswith("P9") for s in loaded.meta["sessions"])
