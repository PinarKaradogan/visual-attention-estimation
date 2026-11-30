"""Testlere özel yardımcılar.

`session_data`, sentetik bir oturumu M0/LOSO testlerinin girdisine çevirir. Pencereler
gerçek pencereleme koduyla (`windowing.build_windows`, P4-06 #35) üretilir.
"""

from __future__ import annotations

import pytest

from visual_attention.core.constants import SECOND_MS
from visual_attention.core.labels import Label
from visual_attention.labeling import second_references
from visual_attention.methods import SessionData
from visual_attention.synthetic import SyntheticSession
from visual_attention.windowing import build_windows


def session_data(s: SyntheticSession) -> SessionData:
    refs = second_references(s.label_intervals, s.duration_ms)
    assert len(refs) == s.duration_ms // SECOND_MS
    return SessionData(
        session_id=s.session_id,
        duration_ms=s.duration_ms,
        windows=tuple(
            build_windows(
                s.features, s.duration_ms, nominal_fps=s.fps, label_intervals=s.label_intervals
            )
        ),
        reference=tuple(Label(r.label) for r in refs),
    )


@pytest.fixture(scope="session")
def make_session_data():
    return session_data
