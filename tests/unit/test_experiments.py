"""Deney çalıştırıcısı testleri (P6-02, #59).

Sentetik oturumlar geçici bir `local_data` klasörüne gerçek dosya biçimleriyle yazılır
(öznitelik CSV + başlıksız ELAN .txt). Sayılar yalnızca kodun çalıştığını gösterir.
"""

import csv
import json
import pickle

import pytest

from visual_attention.experiments import find_label_files, load_dataset
from visual_attention.experiments import run as runmod
from visual_attention.labeling import SessionType, read_elan_tsv
from visual_attention.storage import FeatureStore
from visual_attention.synthetic import (
    FeatureStreamConfig,
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)


def _write_elan_txt(session, path, *, bom=True, trailing_tab=True):
    """ELAN 'Tab-delimited Text' gibi: başlıksız; isteğe bağlı BOM ve satır sonu sekmesi."""
    enc = "utf-8-sig" if bom else "utf-8"
    tail = "\t" if trailing_tab else ""
    with path.open("w", encoding=enc, newline="") as f:
        for iv in session.label_intervals:
            f.write(f"{iv.start_ms}\t{iv.end_ms}\t{iv.label.value}{tail}\r\n")


@pytest.fixture(scope="module")
def dataset_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("exp") / "local_data"
    feats, labels = root / "derived_features", root / "labels"
    labels.mkdir(parents=True)
    store = FeatureStore(feats)
    cfg = SyntheticConfig(stream=FeatureStreamConfig(fps=6.0))
    for i, pid in enumerate(synthetic_participants(3)):
        for st in (SessionType.SCENARIO, SessionType.FREE):
            s = generate_synthetic_session(pid, st, config=cfg)
            store.write(s.features, meta={"nominal_fps": s.fps})
            annot = "A1" if i % 2 == 0 else "A2"
            _write_elan_txt(s, labels / f"{s.session_id}_r1_{annot}.txt")
    return root


def test_elan_reader_accepts_bom_and_trailing_tabs(dataset_dir):
    path = next((dataset_dir / "labels").glob("*.txt"))
    f = read_elan_tsv(path, "test")
    assert f.intervals and f.intervals[0].start_ms == 0


def test_find_label_files_rejects_duplicate_annotators(tmp_path):
    (tmp_path / "P901_SCENARIO_r1_A1.txt").write_text("0\t1000\tMATERYAL\n")
    (tmp_path / "P901_SCENARIO_r1_A2.txt").write_text("0\t1000\tMATERYAL\n")
    with pytest.raises(ValueError, match="birden fazla"):
        find_label_files(tmp_path)


def test_load_dataset_matches_features_and_labels(dataset_dir):
    sessions, sources = load_dataset(dataset_dir / "derived_features", dataset_dir / "labels")
    assert len(sessions) == 6
    for s, src in zip(sessions, sources, strict=True):
        assert s.session_id == src.session_id
        assert len(s.reference) * 1000 >= s.duration_ms > len(s.reference) * 1000 - 1000
        assert s.windows and all(w.session_id == s.session_id for w in s.windows)
        assert src.annotator_id in {"A1", "A2"}


def test_missing_label_is_reported(dataset_dir, tmp_path):
    labels = tmp_path / "labels"
    labels.mkdir()
    for p in list((dataset_dir / "labels").glob("*.txt"))[1:]:
        (labels / p.name).write_bytes(p.read_bytes())
    with pytest.raises(ValueError, match="Etiketi olmayan"):
        load_dataset(dataset_dir / "derived_features", labels)


def test_pilot_is_excluded(dataset_dir, tmp_path):
    sessions, _ = load_dataset(
        dataset_dir / "derived_features",
        dataset_dir / "labels",
        exclude=frozenset({"P901"}),
    )
    assert {s.participant_id for s in sessions} == {"P902", "P903"}


def test_runner_end_to_end_writes_outputs_and_model(dataset_dir, tmp_path, capsys):
    results = tmp_path / "local_data" / "results"
    models = tmp_path / "local_data" / "models"
    rc = runmod.main(
        [
            "--features", str(dataset_dir / "derived_features"),
            "--labels", str(dataset_dir / "labels"),
            "--results", str(results),
            "--model-dir", str(models),
            "--models", "MAJORITY", "M0", "M1",
            "--save-model",
        ]
    )
    assert rc == 0
    (out,) = list(results.iterdir())

    with (out / "session_results.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3 * 6
    assert {r["model_id"] for r in rows} == {"MAJORITY", "M0", "M1"}
    assert set(rows[0]) == set(runmod.RESULT_COLUMNS)

    with (out / "predictions.csv").open(encoding="utf-8") as f:
        preds = list(csv.DictReader(f))
    sessions, _ = load_dataset(dataset_dir / "derived_features", dataset_dir / "labels")
    assert len(preds) == 3 * sum(len(s.reference) for s in sessions)

    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert {"MAJORITY", "M0", "M1", "H3_preview"} <= set(summary)
    assert summary["M1"]["SCENARIO"]["n_sessions"] == 3

    params = json.loads((out / "fold_params.json").read_text(encoding="utf-8"))
    assert set(params["M1"]) == {"P901", "P902", "P903"}
    assert all(p["inner_folds"] == 2 for p in params["M1"].values())

    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["n_sessions"] == 6 and run["saved_model"]

    (pkl,) = list(models.glob("*.pkl"))
    meta = json.loads(pkl.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(meta["trained_on_sessions"]) == 6
    with pkl.open("rb") as f:
        model = pickle.load(f)  # noqa: S301 - kendi ürettiğimiz dosya
    assert model.theta is not None
    s0 = sessions[0]
    assert len(model.predict(s0.windows)) == len(s0.windows)
    assert "Sonuçlar:" in capsys.readouterr().out


def test_same_input_gives_same_results(dataset_dir, tmp_path):
    """Kabul ölçütü (#59): aynı girdiyle iki çalıştırma aynı sonuç dosyalarını verir."""
    outs = []
    for name in ("a", "b"):
        results = tmp_path / name / "local_data" / "results"
        rc = runmod.main(
            [
                "--features", str(dataset_dir / "derived_features"),
                "--labels", str(dataset_dir / "labels"),
                "--results", str(results),
                "--models", "MAJORITY", "M0", "M1",
            ]
        )
        assert rc == 0
        (out,) = list(results.iterdir())
        outs.append(out)
    for fname in ("session_results.csv", "predictions.csv", "fold_params.json", "summary.json"):
        assert (outs[0] / fname).read_bytes() == (outs[1] / fname).read_bytes(), fname
