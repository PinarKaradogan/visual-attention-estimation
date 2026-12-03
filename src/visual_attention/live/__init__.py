"""Canlı yerel prototip: kamera → öznitelik → pencere → model → saniye kararı (P6-05, #62).

Komut satırı: `python -m visual_attention.live --model-path local_data/models/m1.pkl`.
Kamera görüntüsü diske yazılmaz; yalnız sayısal günlük ve oturum özeti üretilir.
"""

from visual_attention.live.pipeline import (
    LIVE_VERSION,
    LivePipeline,
    LiveResult,
    LiveSecond,
    describe,
)

__all__ = ["LIVE_VERSION", "LivePipeline", "LiveResult", "LiveSecond", "describe"]
