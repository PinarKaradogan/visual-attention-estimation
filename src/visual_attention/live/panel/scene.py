"""Panel çizimi için yüz noktaları, el iskeleti ve telefon kutusu (sunum paneli).

Yalnız normalize koordinatlar (0–1) üretilir; görüntü hiçbir yere yazılmaz. Noktalar
öznitelik çıkarıcının zaten hesapladığı MediaPipe sonucundan okunur; kararlar ve öznitelikler
bundan etkilenmez.
"""

from __future__ import annotations

from typing import Any

FACE_POINT_STEP = 3
"""478 yüz noktasından her 3'ünde biri (~160 nokta): çizim için yeter, veri küçük kalır."""

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)
"""MediaPipe el modelinin 21 noktası arasındaki iskelet çizgileri."""


def _xy(point: Any) -> list[float]:
    return [round(float(point.x), 4), round(float(point.y), 4)]


def face_points(result: Any, step: int = FACE_POINT_STEP) -> list[list[float]]:
    """En büyük ilk yüzün seyreltilmiş noktaları; yüz yoksa boş liste."""
    faces = list(getattr(result, "face_landmarks", None) or [])
    if not faces:
        return []
    return [_xy(p) for p in faces[0][::step]]


def hand_points(result: Any) -> list[list[list[float]]]:
    """Her el için 21 nokta (en fazla iki el)."""
    hands = list(getattr(result, "hand_landmarks", None) or [])
    return [[_xy(p) for p in hand] for hand in hands[:2]]


def phone_box(record: Any) -> list[float] | None:
    """Kayıttaki telefon kutusu [x, y, w, h] (sol üst köşe, normalize) ya da None."""
    if record is None:
        return None
    vals = [getattr(record, f"phone_box_{k}", None) for k in ("x", "y", "w", "h")]
    if any(v is None for v in vals):
        return None
    return [round(float(v), 4) for v in vals]  # type: ignore[arg-type]


def scene_from(extractor: Any, record: Any) -> dict[str, Any]:
    """Çıkarıcının son sonuçlarından çizim sahnesi."""
    face = getattr(getattr(extractor, "face", None), "last_result", None)
    hand = getattr(getattr(extractor, "hand", None), "last_result", None)
    return {
        "face": face_points(face),
        "hands": hand_points(hand),
        "phone": phone_box(record),
    }
