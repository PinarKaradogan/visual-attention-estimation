"""Sunum paneli testleri.

Kamera ve MediaPipe yoktur: kareler `FakeVideoSource`'tan, öznitelikler sentetik oturumdan
gelir. Hiçbir test görüntü dosyası yazmaz; önizleme yalnız bellekteki sahte karedir.
"""

import csv
import json
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import numpy as np
import pytest

from visual_attention.capture import FakeVideoSource
from visual_attention.capture.records import FrameRecord
from visual_attention.core import Label
from visual_attention.features.face import FaceFeatureExtractor, features_from_result
from visual_attention.features.hand import HandFeatureExtractor, features_from_hands
from visual_attention.labeling import SessionType
from visual_attention.live import LivePipeline
from visual_attention.live.panel import (
    PanelState,
    RecordingExtractor,
    face_points,
    find_latest_run,
    hand_points,
    load_results,
    phone_box,
    run_panel,
    serve_sessions,
    wait_for_start,
)
from visual_attention.live.panel.scene import scene_from
from visual_attention.live.panel.server import start_server
from visual_attention.live.panel.state import MODE_DONE, MODE_LIVE, MODE_SETUP
from visual_attention.methods import M0RuleModel, M0Thresholds
from visual_attention.metrics import summarize_session
from visual_attention.synthetic import SyntheticConfig, generate_synthetic_session

FPS = 15.0
DURATION_MS = 20_000


@pytest.fixture(scope="module")
def records():
    s = generate_synthetic_session(
        "P901", SessionType.SCENARIO, config=SyntheticConfig.noiseless(fps=FPS)
    )
    return [r for r in s.features if r.timestamp_ms < DURATION_MS]


class FakeClock:
    def __init__(self, step=0.001):
        self.t = 100.0
        self.step = step

    def __call__(self):
        self.t += self.step
        return self.t


class ReplayExtractor:
    """Zaman damgasına göre sentetik kaydı döndürür (0'dan başlayan zaman)."""

    feature_version = "synthetic-replay"

    def __init__(self, records):
        self.by_ts = {r.timestamp_ms: r for r in records}
        self.face = SimpleNamespace(last_result=None)
        self.hand = SimpleNamespace(last_result=None)

    def extract(self, frame, *, phone_now=True):
        return self.by_ts.get(frame.timestamp_ms)


def m0():
    return M0RuleModel(thresholds=M0Thresholds(yaw_deg=20.0, phone_score=0.5, overlap_ratio=0.5))


def pipeline(extractor):
    return LivePipeline(extractor, m0(), "P901_SCENARIO", clock=FakeClock())


def shifted_frames(records, offset_ms, start_after=None, state=None):
    """Kurulum süresini taklit eder: zaman `offset_ms`'ten başlar; N kare sonra Başlat."""
    src = FakeVideoSource("P901_SCENARIO", [offset_ms + r.timestamp_ms for r in records])
    for i, f in enumerate(src.frames()):
        if state is not None and start_after is not None and i == start_after:
            state.start_requested.set()
        yield f


def started(kind="video"):
    """Başlat'a basılmış panel durumu."""
    st = PanelState(source_kind=kind, minutes=None, model_info={})
    st.start_requested.set()
    return st


def P(x, y):  # noqa: N802 - MediaPipe nokta benzeri
    return SimpleNamespace(x=x, y=y)


# --- Sahne ---------------------------------------------------------------------------


def test_scene_points_are_normalized_and_thinned():
    face = SimpleNamespace(face_landmarks=[[P(i / 478, 0.5) for i in range(478)]])
    pts = face_points(face, step=3)
    assert len(pts) == 160 and pts[0] == [0.0, 0.5]
    hands = SimpleNamespace(hand_landmarks=[[P(0.1, 0.2)] * 21, [P(0.3, 0.4)] * 21, [P(0, 0)] * 21])
    hp = hand_points(hands)
    assert len(hp) == 2 and len(hp[0]) == 21 and hp[1][0] == [0.3, 0.4]
    assert face_points(None) == [] and hand_points(SimpleNamespace()) == []
    rec = SimpleNamespace(phone_box_x=0.4, phone_box_y=0.5, phone_box_w=0.1, phone_box_h=0.2)
    assert phone_box(rec) == [0.4, 0.5, 0.1, 0.2]
    assert phone_box(SimpleNamespace(phone_box_x=None)) is None and phone_box(None) is None
    ex = SimpleNamespace(face=SimpleNamespace(last_result=face), hand=None)
    assert scene_from(ex, rec)["phone"] == [0.4, 0.5, 0.1, 0.2]


class FakeLandmarker:
    def __init__(self, result):
        self.result = result

    def detect_for_video(self, image, timestamp_ms):
        return self.result

    def close(self):
        pass


def _frame(ts):
    return FrameRecord("S1", ts, ts, np.zeros((48, 64, 3), dtype=np.uint8))


def test_last_result_is_kept_without_changing_features():
    face_res = SimpleNamespace(face_landmarks=[])
    with FaceFeatureExtractor(landmarker=FakeLandmarker(face_res)) as face:
        assert face.last_result is None
        out = face.extract(_frame(0))
        assert face.last_result is face_res
        assert out == features_from_result(face_res, 64, 48)
    assert face.last_result is None  # kapatınca bırakılır
    hand_res = SimpleNamespace(hand_landmarks=[], handedness=[])
    with HandFeatureExtractor(landmarker=FakeLandmarker(hand_res)) as hand:
        out = hand.extract(_frame(0))
        assert hand.last_result is hand_res
        assert out == features_from_hands(hand_res, 64, 48, None, False)


# --- Durum ---------------------------------------------------------------------------


def test_state_preview_only_in_setup_and_counters_match_official_summary():
    st = PanelState(source_kind="camera", minutes=3, model_info={"model_id": "M1"})
    assert st.mode == MODE_SETUP
    st.set_preview(np.zeros((2, 2, 3)))
    assert st.preview() is not None
    st.set_scene({"face": [[0.1, 0.1]], "hands": [], "phone": None})
    assert st.snapshot()["scene"]["face"] == []  # kurulumda sahne gösterilmez
    st.go_live()
    assert st.preview() is None
    st.set_preview(np.zeros((2, 2, 3)))
    assert st.preview() is None  # canlıda önizleme tutulmaz
    labels = [Label.MATERYAL] * 5 + [Label.TELEFON] * 4 + [Label.BELIRSIZ] + [Label.MATERYAL] * 3
    for i, lab in enumerate(labels):
        st.add_second(SimpleNamespace(
            prediction=SimpleNamespace(label=lab, reason="MODEL"),
            window=SimpleNamespace(end_ms=(i + 2) * 1000, face_detected_ratio=1.0),
            processed_fps=15.0, delay_ms=40.0,
        ))
    snap = st.snapshot()
    off = summarize_session(labels)
    assert snap["summary"]["focus_seconds"] == off.focus_seconds
    assert snap["summary"]["interruptions"] == off.interruption_count == 1
    assert snap["summary"]["belirsiz_ratio"] == pytest.approx(off.belirsiz_ratio)
    assert snap["last"]["label"] == "MATERYAL" and snap["timeline"][0]["t"] == 1
    st.finish({"summary": {}})
    assert st.snapshot()["mode"] == MODE_DONE
    st.restart_requested.set()
    st.reset("LIVE_2")
    snap = st.snapshot()
    assert snap["mode"] == MODE_SETUP and snap["summary"] is None and snap["timeline"] == []
    assert snap["final"] is None and snap["session_id"] == "LIVE_2" and snap["session_count"] == 1
    assert not st.restart_requested.is_set()


# --- İşleme döngüsü ------------------------------------------------------------------


def test_run_panel_rebases_time_and_matches_plain_pipeline(records):
    offset = 7_345  # kurulumda geçen süre
    start_ts = records[30].timestamp_ms  # 30. karede "Başlat"
    st = PanelState(source_kind="camera", minutes=None, model_info={})
    ex = RecordingExtractor(_OffsetReplay(records, start_ts))
    seconds = []
    stopped = run_panel(
        shifted_frames(records, offset, start_after=30, state=st), pipeline(ex), ex, st,
        preview=True, on_second=seconds.append,
    )
    assert stopped is False and st.mode == MODE_LIVE
    assert st.preview() is None
    # Aynı kareler 0'dan başlayan zamanla doğrudan boru hattına verilir: kararlar birebir
    # aynı olmalı (panel karar mantığına dokunmaz; yalnız zamanı 0'dan başlatır).
    plain = pipeline(_OffsetReplay(records, start_ts))
    expected = []
    tail = [r for r in records if r.timestamp_ms >= start_ts]
    for i, r in enumerate(tail):
        img = np.zeros((1, 1, 3), np.uint8)
        f = FrameRecord("P901_SCENARIO", i, r.timestamp_ms - start_ts, img)
        expected += plain.feed(f)
    assert [s.prediction.label for s in seconds] == [s.prediction.label for s in expected]
    assert [s.window.aggregates for s in seconds] == [s.window.aggregates for s in expected]
    assert seconds[0].window.start_ms == 0
    assert len(st.snapshot()["timeline"]) == len(seconds) > 5


class _OffsetReplay(ReplayExtractor):
    def __init__(self, records, offset):
        super().__init__(records)
        self.offset = offset

    def extract(self, frame, *, phone_now=True):
        return self.by_ts.get(frame.timestamp_ms + self.offset)


def test_run_panel_stops_at_limit_and_on_stop(records):
    st = started()
    ex = RecordingExtractor(ReplayExtractor(records))
    pipe = pipeline(ex)
    assert run_panel(shifted_frames(records, 0), pipe, ex, st, preview=False,
                     max_seconds=5) is False
    assert pipe.predictions_end_ms == 5000
    st2 = started()
    st2.stop_requested.set()
    ex2 = RecordingExtractor(ReplayExtractor(records))
    assert run_panel(shifted_frames(records, 0), pipeline(ex2), ex2, st2, preview=False) is True


def test_video_pacing_sleeps_to_match_video_time(records):
    st = started()
    ex = RecordingExtractor(ReplayExtractor(records))
    slept = []
    clock = FakeClock(step=0.0)
    run_panel(shifted_frames(records[:16], 0), pipeline(ex), ex, st, preview=False, pace=True,
              sleep=lambda s: slept.append(s), clock=clock)
    assert slept and slept[-1] == pytest.approx(records[15].timestamp_ms / 1000)


def test_wait_for_start_returns_false_when_stopped():
    st = PanelState(source_kind="video", minutes=None, model_info={})
    st.stop_requested.set()
    assert wait_for_start(st, poll_s=0.001) is False
    st2 = PanelState(source_kind="video", minutes=None, model_info={})
    threading.Timer(0.02, st2.start_requested.set).start()
    assert wait_for_start(st2, poll_s=0.001) is True


def test_recording_extractor_keeps_last_record(records):
    ex = RecordingExtractor(ReplayExtractor(records))
    f = FrameRecord("P901_SCENARIO", 0, records[3].timestamp_ms, np.zeros((1, 1, 3), np.uint8))
    assert ex.extract(f) is records[3] and ex.last_record is records[3]
    assert ex.feature_version == "synthetic-replay" and ex.face is not None


# --- Sonuçlar ------------------------------------------------------------------------


def _write_run(root):
    run = root / "20261203-093522"
    (run / "report").mkdir(parents=True)
    hyp = {"hypotheses": [{"id": "H3a", "description": "M1 makro-F1", "threshold": "≥ 0.7",
                           "mean": 0.97, "ci95_low": 0.93, "ci95_high": 0.99, "median": 0.98,
                           "met": True}]}
    (run / "report" / "hypotheses.json").write_text(json.dumps(hyp), encoding="utf-8")
    cols = ["model_id", "test_participant", "session_id", "session_type", "macro_f1",
            "coverage", "event_f1", "ref_interruptions"]
    with (run / "session_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for p, f1 in (("P01", 0.98), ("P02", 1.0)):
            for model, val in (("MAJORITY", 0.3), ("M0", 0.5), ("M1", f1)):
                w.writerow({"model_id": model, "test_participant": p, "session_id": f"{p}_SCENARIO",
                            "session_type": "SCENARIO", "macro_f1": val, "coverage": 0.9,
                            "event_f1": 0.7, "ref_interruptions": 12})
    (run / "run.json").write_text(json.dumps({
        "participants": ["P01", "P02"], "n_sessions": 2,
        "sources": [{"duration_ms": 1_200_000}, {"duration_ms": 1_200_000}],
    }), encoding="utf-8")
    cm_path = run / "report" / "confusion_M1_SCENARIO.csv"
    with cm_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["reference\\predicted", "MATERYAL", "TELEFON", "DIS_YON", "GECIS", "BELIRSIZ"])
        w.writerow(["MATERYAL", 90, 1, 1, 0, 8])
    sens = root / "sensitivity_20261204-190000"
    sens.mkdir()
    with (sens / "ablation_sessions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["variant", "session_type", "macro_f1"])
        w.writeheader()
        w.writerow({"variant": "-head", "session_type": "SCENARIO", "macro_f1": 0.6})
        w.writerow({"variant": "-head", "session_type": "SCENARIO", "macro_f1": 0.7})
    return run


def test_results_are_aggregated_only(tmp_path):
    run = _write_run(tmp_path)
    assert find_latest_run(tmp_path) == run
    r = load_results(run)
    assert r["available"] and r["run"] == run.name
    assert r["models"]["M1"]["macro_f1"] == pytest.approx(0.99)
    assert r["models"]["M0"]["macro_f1"] == pytest.approx(0.5)
    assert [p["participant"] for p in r["persons"]] == ["P01", "P02"]
    assert r["persons"][0]["m0_macro_f1"] == pytest.approx(0.5)
    assert r["dataset"]["minutes"] == 40.0 and r["dataset"]["reference_interruptions"] == 24
    assert r["confusion"]["M1"]["MATERYAL"]["BELIRSIZ"] == 8 and r["confusion"]["M0"] is None
    assert r["ablation"] == [{"variant": "-head", "macro_f1": pytest.approx(0.65)}]
    assert r["hypotheses"][0]["met"] is True
    assert load_results(None) == {"available": False}
    assert find_latest_run(tmp_path / "yok") is None


# --- Sunucu --------------------------------------------------------------------------


def test_server_routes(tmp_path):
    st = PanelState(source_kind="camera", minutes=3, model_info={"model_id": "M1"})
    server = start_server(st, {"available": False}, port=0, encode=lambda frame: b"JPEG")
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        page = urllib.request.urlopen(base + "/").read().decode("utf-8")
        assert "Görsel Dikkat Kestirimi" in page and "DIŞ_YÖN" in page
        state = json.loads(urllib.request.urlopen(base + "/api/state").read())
        assert state["mode"] == MODE_SETUP and state["model"]["model_id"] == "M1"
        assert json.loads(urllib.request.urlopen(base + "/api/results").read()) == {
            "available": False}
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/setup.jpg")  # önizleme yok
        st.set_preview(np.zeros((2, 2, 3)))
        assert urllib.request.urlopen(base + "/setup.jpg").read() == b"JPEG"
        urllib.request.urlopen(urllib.request.Request(base + "/api/start", method="POST"))
        assert st.start_requested.is_set()
        st.go_live()
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/setup.jpg")  # canlıda görüntü verilmez
        urllib.request.urlopen(urllib.request.Request(base + "/api/stop", method="POST"))
        assert st.stop_requested.is_set()
        urllib.request.urlopen(urllib.request.Request(base + "/api/restart", method="POST"))
        assert st.restart_requested.is_set()
    finally:
        server.shutdown()


class _ClosableReplay(_OffsetReplay):
    def __init__(self, records):
        super().__init__(records, 0)
        self.closed = 0

    def close(self):
        self.closed += 1


def test_serve_sessions_runs_back_to_back_sessions(records):
    """İki oturum: her biri 0'dan başlar, sayaçlar sıfırlanır, çıkarıcı arada kapanır."""
    st = PanelState(source_kind="video", minutes=None, model_info={})
    inner = _ClosableReplay(records)
    ex = RecordingExtractor(inner)
    ended, starts = [], []

    def start_session(sid):
        starts.append(sid)
        return pipeline(ex), None

    def end_session(sid, pipe, interrupted):
        ended.append((sid, pipe.predictions_end_ms, len(st.snapshot()["timeline"])))
        st.restart_requested.set()  # "Yeni oturum"
        return {"summary": {}, "h5": {}}

    ids = iter(["S1", "S2"])
    original_reset = st.reset

    def reset_and_start(sid):  # "Yeni oturum" sonrası "Başlat"
        original_reset(sid)
        st.start_requested.set()

    st.reset = reset_and_start
    n = serve_sessions(
        st, extractor=ex, make_session_id=lambda: next(ids),
        open_frames=lambda: shifted_frames(records, 0),
        start_session=start_session, end_session=end_session,
        preview=False, max_seconds=4, max_sessions=2, poll_s=0.001,
    )
    assert n == 2 and starts == ["S1", "S2"]
    assert ended == [("S1", 4000, 3), ("S2", 4000, 3)]  # ikinci oturum da 0'dan, sayaç sıfır
    assert inner.closed == 2 and st.snapshot()["mode"] == MODE_DONE


def test_serve_sessions_stop_before_start_in_video_mode():
    st = PanelState(source_kind="video", minutes=None, model_info={})
    original_reset = st.reset

    def reset_and_stop(sid):
        original_reset(sid)
        st.stop_requested.set()

    st.reset = reset_and_stop
    ex = RecordingExtractor(SimpleNamespace(extract=None))
    n = serve_sessions(
        st, extractor=ex, make_session_id=lambda: "S1", open_frames=lambda: [],
        start_session=lambda sid: pytest.fail("başlamamalı"),
        end_session=lambda *a: pytest.fail("bitmemeli"),
        preview=False, max_sessions=1, poll_s=0.001,
    )
    assert n == 1 and st.snapshot()["final"]["summary"] is None
