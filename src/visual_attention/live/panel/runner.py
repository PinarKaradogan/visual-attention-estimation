"""Panelin işleme döngüsü: kaynak → (kurulum) → LivePipeline → panel durumu.

Karar mantığı değişmez: kareler mevcut `LivePipeline`'a verilir; panel yalnız sonuçları
gösterir. Canlıya geçişte zaman 0'dan başlatılır (kurulum süresi pencerelere girmez).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from typing import Any

from visual_attention.capture.records import FrameRecord
from visual_attention.live.panel.scene import scene_from
from visual_attention.live.panel.state import MODE_SETUP, PanelState


class RecordingExtractor:
    """Çıkarıcıyı sarar; son öznitelik kaydını panel çizimi için saklar (değiştirmez)."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.last_record: Any = None

    @property
    def feature_version(self) -> str:
        return getattr(self.inner, "feature_version", "unknown")

    @property
    def face(self) -> Any:
        return getattr(self.inner, "face", None)

    @property
    def hand(self) -> Any:
        return getattr(self.inner, "hand", None)

    def extract(self, frame: FrameRecord, *, phone_now: bool = True) -> Any:
        record = self.inner.extract(frame, phone_now=phone_now)
        self.last_record = record
        return record


def wait_for_start(state: PanelState, poll_s: float = 0.05) -> bool:
    """Kare tüketmeden "Başlat"ı bekler (video modu). Durdurulduysa False."""
    while not state.start_requested.is_set():
        if state.stop_requested.is_set():
            return False
        time.sleep(poll_s)
    return True


def run_panel(
    frames: Iterable[FrameRecord],
    pipeline: Any,
    extractor: RecordingExtractor,
    state: PanelState,
    *,
    preview: bool,
    max_seconds: float | None = None,
    pace: bool = False,
    on_second: Callable[[Any], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Kareleri işler. Kurulum modunda (yalnız kamera) önizleme bellekte tutulur.

    Returns:
        Kullanıcı mı durdurdu (True) yoksa süre/akış mı bitti (False).
    """
    limit_ms = None if max_seconds is None else int(max_seconds * 1000)
    t0: int | None = None
    i0 = 0
    wall0 = 0.0
    try:
        for frame in frames:
            if state.stop_requested.is_set():
                return True
            if state.mode == MODE_SETUP:
                if preview and frame.frame is not None:
                    state.set_preview(frame.frame)
                if not state.start_requested.is_set():
                    continue
                state.go_live()
            if t0 is None:
                t0, i0, wall0 = frame.timestamp_ms, frame.frame_index, clock()
            rebased = FrameRecord(
                frame.session_id,
                frame.frame_index - i0,
                frame.timestamp_ms - t0,
                frame.frame,
                frame.source_status,
            )
            if pace:
                wait = wall0 + rebased.timestamp_ms / 1000 - clock()
                if wait > 0:
                    sleep(wait)
            for second in pipeline.feed(rebased):
                state.add_second(second)
                if on_second is not None:
                    on_second(second)
            state.set_scene(scene_from(extractor, extractor.last_record))
            if limit_ms is not None and pipeline.predictions_end_ms >= limit_ms:
                return False
    except KeyboardInterrupt:
        return True
    return False


def serve_sessions(
    state: PanelState,
    *,
    extractor: RecordingExtractor,
    make_session_id: Callable[[], str],
    open_frames: Callable[[], Iterable[FrameRecord]],
    start_session: Callable[[str], tuple[Any, Callable[[Any], None] | None]],
    end_session: Callable[[str, Any, bool], dict[str, Any]],
    preview: bool,
    max_seconds: float | None = None,
    pace: bool = False,
    max_sessions: int | None = None,
    poll_s: float = 0.1,
) -> int:
    """Oturumları art arda yürütür; paneldeki "Yeni oturum" düğmesiyle yenisi başlar.

    Her oturumda sayaçlar sıfırlanır, zaman 0'dan başlar ve öznitelik çıkarıcı kapatılıp
    yeniden açılır (MediaPipe VIDEO modu artan zaman ister). Ctrl+C programı bitirir.

    Returns:
        Tamamlanan oturum sayısı.
    """
    done = 0
    while max_sessions is None or done < max_sessions:
        session_id = make_session_id()
        state.reset(session_id)
        if not preview and not wait_for_start(state, poll_s):
            state.finish({"summary": None, "h5": {}, "session_id": session_id})
        else:
            pipeline, on_second = start_session(session_id)
            interrupted = run_panel(
                open_frames(),
                pipeline,
                extractor,
                state,
                preview=preview,
                max_seconds=max_seconds,
                pace=pace,
                on_second=on_second,
            )
            state.finish(end_session(session_id, pipeline, interrupted))
        close = getattr(extractor.inner, "close", None)
        if close is not None:
            close()
        done += 1
        if max_sessions is not None and done >= max_sessions:
            break
        while not state.restart_requested.is_set():
            time.sleep(poll_s)
    return done
