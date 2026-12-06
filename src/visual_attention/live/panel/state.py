"""Panelin paylaşılan durumu (işleme döngüsü yazar, web sunucusu okur).

Sayaçlar resmî oturum özetiyle aynı fonksiyondan (`metrics.summarize_session`) hesaplanır;
panel kendi tanımını yapmaz. Ham görüntü yalnız kurulum modunda ve yalnız bellekte tutulur.
"""

from __future__ import annotations

import threading
from collections import deque
from typing import Any

from visual_attention.core.labels import Label
from visual_attention.metrics import summarize_session

MODE_SETUP = "setup"
MODE_LIVE = "live"
MODE_DONE = "done"
TIMELINE_SECONDS = 90


class PanelState:
    def __init__(self, *, source_kind: str, minutes: float | None, model_info: dict[str, Any]):
        self._lock = threading.Lock()
        self.source_kind = source_kind
        self.minutes = minutes
        self.model_info = model_info
        self.mode = MODE_SETUP
        self._labels: list[Label] = []
        self._timeline: deque[dict[str, Any]] = deque(maxlen=TIMELINE_SECONDS)
        self._last: dict[str, Any] | None = None
        self._scene: dict[str, Any] = {"face": [], "hands": [], "phone": None}
        self._preview: Any = None  # yalnız kurulum modunda, yalnız bellekte
        self._final: dict[str, Any] | None = None
        self.start_requested = threading.Event()
        self.stop_requested = threading.Event()
        self.restart_requested = threading.Event()
        self.session_id: str | None = None
        self.session_count = 0
        self.error: str | None = None

    def reset(self, session_id: str) -> None:
        """Yeni oturum: sayaçlar ve şerit sıfırlanır, kurulum moduna dönülür."""
        with self._lock:
            self.mode = MODE_SETUP
            self.session_id = session_id
            self.session_count += 1
            self._labels = []
            self._timeline.clear()
            self._last = None
            self._scene = {"face": [], "hands": [], "phone": None}
            self._preview = None
            self._final = None
            self.error = None
        self.start_requested.clear()
        self.stop_requested.clear()
        self.restart_requested.clear()

    # --- işleme döngüsü ---------------------------------------------------------------

    def set_preview(self, frame: Any) -> None:
        with self._lock:
            self._preview = frame if self.mode == MODE_SETUP else None

    def preview(self) -> Any:
        with self._lock:
            return self._preview if self.mode == MODE_SETUP else None

    def go_live(self) -> None:
        with self._lock:
            self.mode = MODE_LIVE
            self._preview = None

    def set_scene(self, scene: dict[str, Any]) -> None:
        with self._lock:
            self._scene = scene

    def add_second(self, second: Any) -> None:
        label = second.prediction.label
        row = {
            "t": second.window.end_ms // 1000 - 1,
            "label": label.value,
            "reason": second.prediction.reason,
            "fps": None if second.processed_fps is None else round(second.processed_fps, 1),
            "delay_ms": None if second.delay_ms is None else round(second.delay_ms),
            "face": None
            if second.window.face_detected_ratio is None
            else round(second.window.face_detected_ratio, 3),
        }
        with self._lock:
            self._labels.append(label)
            self._timeline.append(row)
            self._last = row

    def finish(self, final: dict[str, Any]) -> None:
        with self._lock:
            self.mode = MODE_DONE
            self._final = final
            self._preview = None

    # --- sunucu ---------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            labels = list(self._labels)
            s = summarize_session(labels) if labels else None
            return {
                "mode": self.mode,
                "session_id": self.session_id,
                "session_count": self.session_count,
                "source": self.source_kind,
                "minutes": self.minutes,
                "model": self.model_info,
                "last": self._last,
                "timeline": list(self._timeline),
                "scene": self._scene if self.mode == MODE_LIVE else {"face": [], "hands": [],
                                                                     "phone": None},
                "summary": None
                if s is None
                else {
                    "seconds": s.total_seconds,
                    "focus_seconds": s.focus_seconds,
                    "focus_ratio": s.focus_ratio,
                    "interruptions": s.interruption_count,
                    "belirsiz_ratio": s.belirsiz_ratio,
                },
                "final": self._final,
                "error": self.error,
            }
