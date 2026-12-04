"""Sentetik demo veri seti komutu (P6-08, #64). SENTETİKTİR."""

from __future__ import annotations

from pathlib import Path

import pytest

from visual_attention.labeling import parse_elan_filename, read_elan_tsv
from visual_attention.labeling.elan import SessionType
from visual_attention.storage import FeatureStore
from visual_attention.synthetic import (
    SYNTHETIC_FEATURE_VERSION,
    SYNTHETIC_LABEL_VERSION,
    generate_synthetic_session,
)
from visual_attention.synthetic.__main__ import main, write_demo_dataset

OUT = Path("local_data/synthetic_demo")
SCENARIO = (SessionType.SCENARIO,)


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """Öznitelik deposu local_data/ ister: geçici klasörde çalış, depoya dokunma."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.name.endswith(".meta.json")
    }


def test_writes_features_and_labels_that_match(in_tmp):
    sessions = write_demo_dataset(OUT, 2, session_types=SCENARIO)
    assert sessions == ["P901_SCENARIO", "P902_SCENARIO"]

    store = FeatureStore(OUT / "features")
    for sid in sessions:
        expected = generate_synthetic_session(sid.split("_")[0], SessionType.SCENARIO)
        assert store.read(SYNTHETIC_FEATURE_VERSION, sid) == list(expected.features)
        meta = store.read_meta(SYNTHETIC_FEATURE_VERSION, sid)
        assert meta["source_mode"] == "SYNTHETIC"
        assert meta["nominal_fps"] == expected.fps

        label_file = OUT / "labels" / f"{sid}_r1_A1.tsv"
        info = parse_elan_filename(label_file)
        assert (info.session_id, info.annotator_id) == (sid, "A1")
        back = read_elan_tsv(label_file, SYNTHETIC_LABEL_VERSION)
        assert [(iv.start_ms, iv.end_ms, iv.label) for iv in back.intervals] == [
            (iv.start_ms, iv.end_ms, iv.label) for iv in expected.label_intervals
        ]


def test_both_session_types_by_default(in_tmp):
    sessions = write_demo_dataset(OUT, 2)
    assert sessions == ["P901_SCENARIO", "P901_FREE", "P902_SCENARIO", "P902_FREE"]
    assert len(list((OUT / "labels").glob("*.tsv"))) == 4


def test_same_seed_gives_same_files(in_tmp):
    write_demo_dataset(Path("local_data/a"), 2, session_types=SCENARIO)
    write_demo_dataset(Path("local_data/b"), 2, session_types=SCENARIO)
    assert _files(Path("local_data/a")) == _files(Path("local_data/b"))


def test_refuses_non_empty_folder_without_overwrite(in_tmp):
    write_demo_dataset(OUT, 2, session_types=SCENARIO)
    with pytest.raises(FileExistsError):
        write_demo_dataset(OUT, 2, session_types=SCENARIO)
    assert write_demo_dataset(OUT, 2, session_types=SCENARIO, overwrite=True)


def test_needs_two_participants(in_tmp):
    with pytest.raises(ValueError, match="en az 2"):
        write_demo_dataset(OUT, 1)


def test_refuses_folder_outside_local_data(in_tmp):
    with pytest.raises(ValueError, match="local_data"):
        write_demo_dataset(Path("demo"), 2, session_types=SCENARIO)


def test_cli(in_tmp, capsys):
    assert main(["--participants", "2", "--scenario-only"]) == 0
    assert "SENTETİK" in capsys.readouterr().out
    assert sorted(p.name for p in (OUT / "labels").iterdir()) == [
        "P901_SCENARIO_r1_A1.tsv",
        "P902_SCENARIO_r1_A1.tsv",
    ]
