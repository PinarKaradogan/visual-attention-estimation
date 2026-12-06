"""Panelin "Sonuçlar" sekmesi için toplu sonuçları okur (yalnız sayılar).

Kaynaklar `local_data/results/` altındaki P6-02/P6-03/P6-04 çıktılarıdır; gönüllü görüntüsü,
etiket dosyası ya da kimlik okunmaz. Bulunamayan parça boş bırakılır, panel yine çalışır.
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_RESULTS_ROOT = Path("local_data/results")
MODELS = ("MAJORITY", "M0", "M1")
LABEL_ORDER = ("MATERYAL", "TELEFON", "DIS_YON", "BELIRSIZ")


def find_latest_run(root: Path = DEFAULT_RESULTS_ROOT) -> Path | None:
    """Raporu üretilmiş en son çalıştırma klasörü."""
    if not root.is_dir():
        return None
    runs = sorted(
        p for p in root.iterdir() if p.is_dir() and (p / "report" / "hypotheses.json").is_file()
    )
    return runs[-1] if runs else None


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _f(x: str | None) -> float | None:
    return None if x in (None, "", "None") else float(x)


def _mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def _confusion(path: Path) -> dict[str, dict[str, int]] | None:
    rows = _read_csv(path)
    if not rows:
        return None
    key = next(iter(rows[0]))  # "reference\predicted"
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        ref = r[key]
        if ref in LABEL_ORDER:
            out[ref] = {p: int(r.get(p) or 0) for p in LABEL_ORDER}
    return out


def _ablation(run_dir: Path) -> list[dict[str, Any]]:
    """Grup çıkarma (#61): ana klasörün yanındaki en son sensitivity_* içinden."""
    candidates = sorted(run_dir.parent.glob("sensitivity_*/ablation_sessions.csv"))
    if not candidates:
        return []
    groups: dict[str, list[float | None]] = defaultdict(list)
    for r in _read_csv(candidates[-1]):
        if r.get("session_type") == "SCENARIO":
            groups[r["variant"]].append(_f(r.get("macro_f1")))
    return [{"variant": v, "macro_f1": _mean(vals)} for v, vals in sorted(groups.items())]


def load_results(run_dir: Path | None) -> dict[str, Any]:
    if run_dir is None or not run_dir.is_dir():
        return {"available": False}
    report = run_dir / "report"
    hyp = json.loads((report / "hypotheses.json").read_text(encoding="utf-8")) if (
        report / "hypotheses.json"
    ).is_file() else {}
    sessions = _read_csv(run_dir / "session_results.csv")

    per_model: dict[str, dict[str, Any]] = {}
    for m in MODELS:
        rows = [r for r in sessions if r["model_id"] == m and r["session_type"] == "SCENARIO"]
        per_model[m] = {
            "macro_f1": _mean([_f(r["macro_f1"]) for r in rows]),
            "coverage": _mean([_f(r["coverage"]) for r in rows]),
            "event_f1": _mean([_f(r["event_f1"]) for r in rows]),
        }
    persons = [
        {
            "participant": r["test_participant"],
            "macro_f1": _f(r["macro_f1"]),
            "coverage": _f(r["coverage"]),
        }
        for r in sessions
        if r["model_id"] == "M1" and r["session_type"] == "SCENARIO"
    ]
    persons_m0 = {
        r["test_participant"]: _f(r["macro_f1"])
        for r in sessions
        if r["model_id"] == "M0" and r["session_type"] == "SCENARIO"
    }
    for p in persons:
        p["m0_macro_f1"] = persons_m0.get(p["participant"])

    run_info = {}
    if (run_dir / "run.json").is_file():
        run_info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    srcs = run_info.get("sources", [])
    ref_rows = [r for r in sessions if r["model_id"] == "MAJORITY"]
    dataset = {
        "participants": len(run_info.get("participants", [])) or None,
        "sessions": run_info.get("n_sessions"),
        "minutes": round(sum(s.get("duration_ms", 0) for s in srcs) / 60000, 1) if srcs else None,
        "scenario_sessions": sum(r["session_type"] == "SCENARIO" for r in ref_rows),
        "free_sessions": sum(r["session_type"] == "FREE" for r in ref_rows),
        "reference_interruptions": int(sum(_f(r["ref_interruptions"]) or 0 for r in ref_rows)),
    }
    return {
        "available": True,
        "run": run_dir.name,
        "hypotheses": [
            {k: h.get(k) for k in ("id", "description", "threshold", "mean", "ci95_low",
                                   "ci95_high", "median", "met")}
            for h in hyp.get("hypotheses", [])
        ],
        "models": per_model,
        "persons": sorted(persons, key=lambda p: p["participant"]),
        "confusion": {
            m: _confusion(report / f"confusion_{m}_SCENARIO.csv") for m in ("M0", "M1")
        },
        "ablation": _ablation(run_dir),
        "dataset": dataset,
    }
