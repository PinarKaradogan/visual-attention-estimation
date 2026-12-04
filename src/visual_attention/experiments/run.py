"""Tek komutla deney: çoğunluk tabanı, M0 ve M1 için kişi-bazlı LOSO (P6-02, #59).

Kullanım (proje klasöründe, .venv etkin):
    set PYTHONPATH=src
    python -m visual_attention.experiments.run --save-model

Akış (v5 §2.7): öznitelik + etiket → 2 sn pencere → dış LOSO (test kişisinin iki oturumu
birlikte dışarıda) → pencere tahmini → TimelineResolver → 1 sn karar → insan 1 sn referansı.
Ayar ve θ seçimleri yalnız eğitim kişilerinde yapılır (M0: iç GroupKFold; M1: iç GroupKFold).

Çıktılar `local_data/results/<zaman>/` altına yazılır (Git'e girmez):
- session_results.csv : model × oturum ölçümleri (makro-F1, kapsam, odak, kesinti, olay F1)
- predictions.csv     : model × oturum × saniye; referans ve tahmin (P6-03 istatistikleri için)
- fold_params.json    : her katlamada seçilen ayarlar ve iç doğrulama puanları
- summary.json        : model × oturum türü ortalamaları (ön özet; testler P6-03'te)
- run.json            : sürümler, veri kaynakları, komut

`--save-model`: LOSO'dan sonra M1 aynı seçim yöntemiyle bütün oturumlarla eğitilip
`local_data/models/` altına kaydedilir (canlı prototip #62 için). Bu model değerlendirmede
kullanılmaz; doğruluk yalnız LOSO sonuçlarından raporlanır.
"""

from __future__ import annotations

import argparse
import csv
import json
import pickle
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from visual_attention.experiments.data import (
    DEFAULT_LABELS,
    PILOT_PARTICIPANTS,
    SessionSource,
    load_dataset,
    sources_json,
)
from visual_attention.methods import (
    M1_VERSION,
    M0RuleModel,
    M1RandomForest,
    MajorityBaseline,
    SessionData,
    SessionResult,
    run_loso,
)
from visual_attention.storage import DEFAULT_ROOT

DEFAULT_RESULTS = Path("local_data/results")
DEFAULT_MODELS = Path("local_data/models")
RUNNER_VERSION = "exp-0.1.0"

MODEL_FACTORIES: dict[str, Callable[[], object]] = {
    "MAJORITY": MajorityBaseline,
    "M0": M0RuleModel,
    "M1": M1RandomForest,
}

RESULT_COLUMNS = (
    "model_id",
    "test_participant",
    "session_id",
    "session_type",
    "macro_f1",
    "coverage",
    "belirsiz_ratio",
    "ref_focus_s",
    "pred_focus_s",
    "focus_abs_error_s",
    "ref_focus_ratio",
    "pred_focus_ratio",
    "ref_interruptions",
    "pred_interruptions",
    "interruption_abs_error",
    "event_tp",
    "event_fp",
    "event_fn",
    "event_f1",
)


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


def result_row(r: SessionResult) -> dict[str, object]:
    e = r.errors
    return {
        "model_id": r.model_id,
        "test_participant": r.test_participant,
        "session_id": r.session_id,
        "session_type": r.session_type,
        "macro_f1": _r(r.macro_f1),
        "coverage": _r(r.coverage),
        "belirsiz_ratio": _r(r.belirsiz_ratio),
        "ref_focus_s": e.reference.focus_seconds,
        "pred_focus_s": e.predicted.focus_seconds,
        "focus_abs_error_s": e.focus_abs_error_s,
        "ref_focus_ratio": _r(e.reference.focus_ratio),
        "pred_focus_ratio": _r(e.predicted.focus_ratio),
        "ref_interruptions": e.reference.interruption_count,
        "pred_interruptions": e.predicted.interruption_count,
        "interruption_abs_error": e.interruption_count_abs_error,
        "event_tp": e.events.tp,
        "event_fp": e.events.fp,
        "event_fn": e.events.fn,
        "event_f1": _r(e.events.f1),
    }


def _mean(values: Sequence[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return _r(statistics.fmean(vals)) if vals else None


def summarize(results: Sequence[SessionResult]) -> dict[str, object]:
    """Model × oturum türü ortalamaları. Senaryoda her kişinin tek oturumu olduğundan ortalama
    kişi başı ortalamadır. Bu bir ön özettir; güven aralıkları ve testler P6-03'tedir."""
    out: dict[str, object] = {}
    for model in sorted({r.model_id for r in results}):
        per_type: dict[str, object] = {}
        for st in sorted({r.session_type for r in results}):
            rs = [r for r in results if r.model_id == model and r.session_type == st]
            if not rs:
                continue
            per_type[st] = {
                "n_sessions": len(rs),
                "mean_macro_f1": _mean([r.macro_f1 for r in rs]),
                "mean_coverage": _mean([r.coverage for r in rs]),
                "mean_belirsiz_ratio": _mean([r.belirsiz_ratio for r in rs]),
                "focus_mae_s": _mean([r.errors.focus_abs_error_s for r in rs]),
                "mean_event_f1": _mean([r.errors.events.f1 for r in rs]),
            }
        out[model] = per_type
    m0 = out.get("M0", {}).get("SCENARIO", {}).get("mean_macro_f1")  # type: ignore[union-attr]
    m1 = out.get("M1", {}).get("SCENARIO", {}).get("mean_macro_f1")  # type: ignore[union-attr]
    out["H3_preview"] = {
        "m1_minus_m0_scenario_macro_f1": None if m0 is None or m1 is None else _r(m1 - m0),
        "note": "Ön bakış; eşik karşılaştırması ve istatistik P6-03 (#60) ile raporlanır.",
    }
    return out


def write_results(
    out_dir: Path,
    results: Sequence[SessionResult],
    sessions: Sequence[SessionData],
) -> None:
    with (out_dir / "session_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RESULT_COLUMNS)
        w.writeheader()
        for r in results:
            w.writerow(result_row(r))

    refs = {s.session_id: s.reference for s in sessions}
    with (out_dir / "predictions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model_id", "session_id", "second", "reference", "predicted"])
        for r in results:
            for sec, (ref, pred) in enumerate(zip(refs[r.session_id], r.predicted, strict=True)):
                w.writerow([r.model_id, r.session_id, sec, ref.value, pred.value])

    params: dict[str, dict[str, object]] = {}
    for r in results:
        params.setdefault(r.model_id, {})[r.test_participant] = r.params
    (out_dir / "fold_params.json").write_text(
        json.dumps(params, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summarize(results), ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def save_final_model(
    sessions: Sequence[SessionData], sources: Sequence[SessionSource], models_dir: Path
) -> Path:
    """M1'i bütün oturumlarla (LOSO ile aynı seçim yöntemi) eğitip kaydeder."""
    model = M1RandomForest()
    model.fit([w for s in sessions for w in s.windows])
    feature_version = sources[0].feature_version
    models_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{M1_VERSION}_{datetime.now():%Y%m%d-%H%M%S}"
    path = models_dir / f"{stem}.pkl"
    with path.open("wb") as f:
        pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
    meta = {
        "model_id": model.model_id,
        "params": model.params,
        "feature_version": feature_version,
        "trained_on_sessions": [s.session_id for s in sessions],
        "runner_version": RUNNER_VERSION,
        "git_commit": _git_commit(),
        "note": "Canlı prototip içindir; doğruluk yalnız LOSO sonuçlarından raporlanır.",
    }
    path.with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--features", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    ap.add_argument("--feature-version", default=None)
    ap.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    ap.add_argument("--models", nargs="+", default=list(MODEL_FACTORIES), choices=MODEL_FACTORIES)
    ap.add_argument("--save-model", action="store_true", help="M1'i tüm veriyle eğitip kaydet")
    ap.add_argument("--model-dir", type=Path, default=DEFAULT_MODELS)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    t0 = time.monotonic()
    sessions, sources = load_dataset(
        args.features, args.labels, feature_version=args.feature_version
    )
    persons = sorted({s.participant_id for s in sessions})
    print(
        f"Veri: {len(sessions)} oturum, {len(persons)} kişi ({', '.join(persons)}), "
        f"{sum(len(s.windows) for s in sessions)} pencere, "
        f"{sum(len(s.reference) for s in sessions) / 60:.1f} dk"
    )
    for src in sources:
        if src.unlabeled_seconds:
            print(
                f"  not: {src.session_id} etiketsiz {src.unlabeled_seconds} sn "
                "(bilinmiyor sayılır)"
            )

    out_dir = args.results / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=False)

    results: list[SessionResult] = []
    for name in args.models:
        t = time.monotonic()
        print(f"{name}: LOSO {len(persons)} katlama ...", flush=True)
        rs = run_loso(sessions, MODEL_FACTORIES[name])  # type: ignore[arg-type]
        results.extend(rs)
        sc = [r.macro_f1 for r in rs if r.session_type == "SCENARIO" and r.macro_f1 is not None]
        mean = statistics.fmean(sc) if sc else float("nan")
        print(f"  bitti ({time.monotonic() - t:.0f} sn); senaryo ort. makro-F1 = {mean:.3f}")

    write_results(out_dir, results, sessions)
    run_info = {
        "runner_version": RUNNER_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "models": args.models,
        "excluded_participants": sorted(PILOT_PARTICIPANTS),
        "n_sessions": len(sessions),
        "participants": persons,
        "elapsed_s": round(time.monotonic() - t0, 1),
        "sources": json.loads(sources_json(sources)),
    }
    if args.save_model:
        path = save_final_model(sessions, sources, args.model_dir)
        run_info["saved_model"] = str(path)
        print(f"Model kaydedildi: {path}")
    (out_dir / "run.json").write_text(
        json.dumps(run_info, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(f"Sonuçlar: {out_dir}  (toplam {time.monotonic() - t0:.0f} sn)")
    print(json.dumps(summarize(results), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
