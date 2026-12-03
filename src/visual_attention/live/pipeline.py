"""Canlı akış: kare → öznitelik → 2 sn pencere → model → saniye kararı (P6-05, #62).

Kaynak: öneri v5 §2.5 (yerel prototip), H5; docs/architecture.md §4.1 (TimelineResolver).

- Her tam saniye `t`'de (t ≥ 2000) `[t-2000, t)` penceresi `windowing.build_window` ile
  üretilir; kayıtlı videoyla aynı özet kodu kullanılır.
- Pencerenin tahmini, resolver kuralı 2 gereği yalnız `[t-1000, t)` dilimine aittir. Bu yüzden
  canlıda her saniyenin kararı pencere biter bitmez hazırdır. Oturum sonunda
  `resolve_timeline` bütün tahminlere bir kez uygulanır; canlı kararlar onunla aynıdır.
- Kareler yalnız bellekte tutulur; hiçbir kare diske yazılmaz.
- Ölçümler (H5): kare başına işlem süresi, işlenen FPS, karar gecikmesi (pencere sonu →
  karar; olay → karar üst sınırı bunun +1 sn'sidir), yüz tespit oranı, BELIRSIZ oranı.
"""

from __future__ import annotations

import statistics
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from visual_attention.capture import FrameRecord, SourceStatus
from visual_attention.core import (
    SECOND_MS,
    WINDOW_MS,
    FaceStatus,
    FeatureRecord,
    Label,
    Prediction,
    SecondDecision,
    WindowRecord,
)
from visual_attention.metrics.session import (
    SessionSummary,
    labels_from_decisions,
    summarize_session,
)
from visual_attention.timeline import resolve_timeline
from visual_attention.windowing import build_window

LIVE_VERSION = "live-0.1.0"


@dataclass(frozen=True, slots=True)
class LiveSecond:
    """Bir saniyenin canlı kararı ve ölçümleri."""

    window: WindowRecord
    prediction: Prediction
    frames_in_window: int
    processed_fps: float
    """Pencerede işlenen kare sayısı / 2 sn."""
    proc_ms_mean: float | None
    """Penceredeki karelerin ortalama işlem süresi (öznitelik çıkarma)."""
    delay_ms: float | None
    """Pencere sonundan kararın hazır olmasına kadar geçen süre."""

    @property
    def second_start_ms(self) -> int:
        return self.prediction.end_ms - SECOND_MS


@dataclass(frozen=True, slots=True)
class LiveResult:
    """Oturum sonu: zaman çizelgesi, özet ve H5 ölçümleri."""

    session_id: str
    model_id: str
    predictions: tuple[Prediction, ...]
    decisions: tuple[SecondDecision, ...]
    summary: SessionSummary | None
    stats: dict[str, Any]


def _percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[k]


class LivePipeline:
    """Kareleri tek tek alır; her tam saniyede bir pencere kararı üretir.

    Args:
        extractor: `extract(frame, phone_now=...)` sağlayan öznitelik çıkarıcı
            (`features.FeatureExtractor`).
        model: Eğitilmiş pencere modeli (`predict(windows)`; M0 ya da M1).
        session_id: Oturum kodu (ör. `LIVE_20261202_1530`).
        phone_every: Telefon her kaç karede bir aransın (1 = her kare; B planı 3).
        nominal_fps: Kameranın bildirdiği FPS (`coverage_ratio` için).
        clock: Saniye döndüren monotonik saat (testlerde değiştirilir).
    """

    def __init__(
        self,
        extractor: Any,
        model: Any,
        session_id: str,
        *,
        phone_every: int = 1,
        nominal_fps: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if phone_every < 1:
            raise ValueError("phone_every en az 1 olmalı")
        self.extractor = extractor
        self.model = model
        self.session_id = session_id
        self.phone_every = phone_every
        self.nominal_fps = nominal_fps
        self._clock = clock
        self._feature_version: str = getattr(extractor, "feature_version", "unknown")

        self._buffer: deque[tuple[FeatureRecord, float]] = deque()
        self._next_end = WINDOW_MS
        self._ok_frames = 0
        self._records = 0
        self._face_frames = 0
        self._proc_ms: list[float] = []
        self._delays: list[float] = []
        self._predictions: list[Prediction] = []
        self._offset: float | None = None
        """Kare zamanını saate çeviren fark: saat ≈ offset + timestamp_ms / 1000."""
        self._started: float | None = None

    # --- akış -----------------------------------------------------------------------

    @property
    def predictions_end_ms(self) -> int:
        """Kararı üretilmiş son pencerenin bitişi (henüz yoksa 0)."""
        return self._predictions[-1].end_ms if self._predictions else 0

    def feed(self, frame: FrameRecord) -> list[LiveSecond]:
        """Bir kareyi işler; tamamlanan pencerelerin kararlarını döndürür."""
        now = self._clock()
        if self._started is None:
            self._started = now
        out = self._emit_until(frame.timestamp_ms)
        if frame.source_status is not SourceStatus.OK or frame.frame is None:
            return out
        if self._offset is None:
            self._offset = now - frame.timestamp_ms / 1000

        phone_now = self._ok_frames % self.phone_every == 0
        self._ok_frames += 1
        t0 = self._clock()
        record = self.extractor.extract(frame, phone_now=phone_now)
        proc_ms = (self._clock() - t0) * 1000
        self._proc_ms.append(proc_ms)
        if record is not None:
            self._records += 1
            self._face_frames += record.face_status is FaceStatus.VALID
            self._buffer.append((record, proc_ms))
        return out

    def _emit_until(self, timestamp_ms: int) -> list[LiveSecond]:
        """`timestamp_ms`'e kadar biten bütün pencereleri üretir (zaman sırası korunur)."""
        out: list[LiveSecond] = []
        while timestamp_ms >= self._next_end:
            out.append(self._emit(self._next_end))
            self._next_end += SECOND_MS
        return out

    def _emit(self, end_ms: int) -> LiveSecond:
        start_ms = end_ms - WINDOW_MS
        while self._buffer and self._buffer[0][0].timestamp_ms < start_ms:
            self._buffer.popleft()
        inside = [(r, ms) for r, ms in self._buffer if r.timestamp_ms < end_ms]
        records = [r for r, _ in inside]
        window = build_window(
            records,
            start_ms,
            end_ms,
            session_id=self.session_id,
            feature_version=self._feature_version,
            window_index=start_ms // SECOND_MS,
            nominal_fps=self.nominal_fps,
        )
        (prediction,) = self.model.predict([window])
        delay = None
        if self._offset is not None:
            delay = max(0.0, (self._clock() - self._offset) * 1000 - end_ms)
            self._delays.append(delay)
        self._predictions.append(prediction)
        proc = [ms for _, ms in inside]
        return LiveSecond(
            window=window,
            prediction=prediction,
            frames_in_window=len(records),
            processed_fps=len(records) / (WINDOW_MS / 1000),
            proc_ms_mean=statistics.fmean(proc) if proc else None,
            delay_ms=delay,
        )

    # --- oturum sonu ----------------------------------------------------------------

    def finish(self) -> LiveResult:
        """Oturumu kapatır: resolver ile zaman çizelgesi, özet ve ölçümler."""
        preds = tuple(self._predictions)
        duration_ms = preds[-1].end_ms if preds else 0
        decisions = tuple(resolve_timeline(preds, duration_ms)) if preds else ()
        summary = summarize_session(labels_from_decisions(decisions)) if decisions else None
        elapsed = (self._clock() - self._started) if self._started is not None else 0.0
        model_id = getattr(self.model, "model_id", "unknown")
        stats: dict[str, Any] = {
            "live_version": LIVE_VERSION,
            "model_id": model_id,
            "feature_version": self._feature_version,
            "phone_every": self.phone_every,
            "duration_s": duration_ms / 1000,
            "wall_s": round(elapsed, 3),
            "frames_ok": self._ok_frames,
            "frames_processed": self._records,
            "processed_fps": round(self._records / elapsed, 2) if elapsed > 0 else None,
            "proc_ms_median": _round(statistics.median(self._proc_ms) if self._proc_ms else None),
            "proc_ms_p95": _round(_percentile(self._proc_ms, 0.95)),
            "delay_ms_median": _round(statistics.median(self._delays) if self._delays else None),
            "delay_ms_p95": _round(_percentile(self._delays, 0.95)),
            "delay_ms_max": _round(max(self._delays) if self._delays else None),
            "face_ratio": round(self._face_frames / self._records, 4) if self._records else None,
            "belirsiz_ratio": round(summary.belirsiz_ratio, 4) if summary else None,
        }
        return LiveResult(
            session_id=self.session_id,
            model_id=model_id,
            predictions=preds,
            decisions=decisions,
            summary=summary,
            stats=stats,
        )


def _round(v: float | None, nd: int = 1) -> float | None:
    return None if v is None else round(v, nd)


def describe(second: LiveSecond) -> str:
    """Konsol satırı: saat, karar, gerekçe, FPS, yüz oranı, gecikme."""
    s = second.second_start_ms // SECOND_MS
    face = second.window.face_detected_ratio
    face_txt = "  -" if face is None else f"{100 * face:3.0f}"
    delay = "-" if second.delay_ms is None else f"{second.delay_ms:.0f}"
    label = second.prediction.label
    mark = "!" if label is not Label.MATERYAL and label is not Label.BELIRSIZ else " "
    return (
        f"{s // 60:02d}:{s % 60:02d} {mark}{label.value:<9} {second.prediction.reason:<15} "
        f"FPS {second.processed_fps:4.1f}  yüz %{face_txt}  gecikme {delay} ms"
    )
