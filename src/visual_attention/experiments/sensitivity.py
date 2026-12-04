"""Grup çıkarma ve duyarlılık analizleri (P6-04, #61; v5 §2.7).

Kullanım (proje klasöründe, .venv etkin, PYTHONPATH=src):
    python -m visual_attention.experiments.sensitivity local_data/results/<ana çalıştırma>

Ana çalıştırma (P6-02) yalnız okunur, hiçbir dosyası değişmez. Ana sonuçlar her zaman
önceden sabitlenmiş ayarlarla (2 sn pencere, 3 sn kesinti, bütün öznitelikler) verilir; bu
modül yalnız ek tablolar üretir.

Üç analiz (`--parts` ile seçilir):
1. ablation : M1, bir öznitelik grubu çıkarılarak aynı LOSO yöntemiyle yeniden eğitilir.
   Gruplar dedektöre göredir; bir grup çıkarıldığında o dedektör hiç yokmuş gibi olur. El ve
   telefon kutusunun birlikte gerektirdiği iki öznitelik (`hand_phone_distance_norm`,
   `hand_phone_overlap`) hem el hem telefon grubunda çıkarılır (Bahar onayı, 2026-12-04).
2. gap      : Kesinti eşiği 2 ve 5 sn. Model yeniden eğitilmez; ana çalıştırmanın 1 sn
   tahminleri ve referans aynı eşikle yeniden sayılır. 3 sn satırı ana sonuçla
   karşılaştırılarak doğrulanır.
3. window   : 3 sn pencere (1 sn kaydırma); MAJORITY, M0, M1 aynı LOSO ile yeniden çalışır.

Çıktı: `<ana çalıştırma klasörünün üstü>/sensitivity_<zaman>/` (Git'e girmez)
- ablation_sessions.csv, window_sessions.csv : varyant × model × oturum ölçümleri
- gap_sessions.csv                           : eşik × model × oturum kesinti ölçümleri
- summary.json, summary.md                   : ana sonuca göre farklar ve tablolar
- run.json                                   : sürümler, girdiler, komut

Karşılaştırmalar keşifseldir: kişi bazlı farkın ortalaması, %95 bootstrap GA ve kesin
Wilcoxon p (çoklu karşılaştırma düzeltmesi yapılmaz, hipotez kararı verilmez).
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from visual_attention.analysis.stats import describe, wilcoxon_signed_rank
from visual_attention.core.constants import INTERRUPTION_MIN_S, WINDOW_MS
from visual_attention.core.labels import Label
from visual_attention.experiments.data import DEFAULT_LABELS, load_dataset
from visual_attention.experiments.run import (
    MODEL_FACTORIES,
    RESULT_COLUMNS,
    _git_commit,
    result_row,
)
from visual_attention.methods import M1RandomForest, SessionResult, run_loso
from visual_attention.methods.m1 import FEATURE_NAMES
from visual_attention.metrics.session import compare_sessions
from visual_attention.storage import DEFAULT_ROOT
from visual_attention.windowing.builder import BOOLEAN_FIELDS, NUMERIC_FIELDS

SENSITIVITY_VERSION = "sens-0.1.0"
PARTS = ("ablation", "gap", "window")
GAP_THRESHOLDS_S = (2, INTERRUPTION_MIN_S, 5)
WINDOW_SENSITIVITY_MS = 3_000
PRIMARY = "SCENARIO"
MAIN = "ana"

_HAND_PHONE = ("hand_phone_distance_norm", "hand_phone_overlap")


def _columns(fields: Sequence[str]) -> tuple[str, ...]:
    """Ham alan adlarından M1 sütun adları (`_mean/_std/_delta` veya `_ratio`)."""
    out: list[str] = []
    for f in fields:
        if f in NUMERIC_FIELDS:
            out += [f"{f}_{s}" for s in ("mean", "std", "delta")]
        elif f in BOOLEAN_FIELDS:
            out.append(f"{f}_ratio")
        else:
            out.append(f)
    return tuple(out)


FEATURE_GROUPS: dict[str, tuple[str, ...]] = {
    "head_eye": _columns(
        (
            "head_yaw_deg",
            "head_pitch_deg",
            "head_roll_deg",
            "eye_aspect_ratio_left",
            "eye_aspect_ratio_right",
            "face_detected_ratio",
            "abs_head_yaw_deg_mean",
        )
    ),
    "hand": _columns(
        (
            "hand_count",
            "left_wrist_x",
            "left_wrist_y",
            "right_wrist_x",
            "right_wrist_y",
            "hand_detected_ratio",
            *_HAND_PHONE,
        )
    ),
    "phone": _columns(
        (
            "phone_score",
            "phone_box_x",
            "phone_box_y",
            "phone_box_w",
            "phone_box_h",
            "phone_visible_ratio",
            *_HAND_PHONE,
        )
    ),
}
"""Baş/göz, el, telefon (#61 kapsamı). Her M1 sütunu en az bir gruptadır (testle denetlenir)."""

GROUP_TITLES = {"head_eye": "baş/göz", "hand": "el", "phone": "telefon"}

GAP_COLUMNS = (
    "threshold_s",
    "model_id",
    "test_participant",
    "session_id",
    "session_type",
    "ref_interruptions",
    "pred_interruptions",
    "interruption_abs_error",
    "event_tp",
    "event_fp",
    "event_fn",
    "event_f1",
)


# --------------------------------------------------------------------------- girdiler


def _f(x: str) -> float | None:
    return None if x in ("", "None") else float(x)


def read_main_results(run_dir: Path) -> list[dict[str, object]]:
    """Ana çalıştırmanın `session_results.csv` satırları (sayılar float)."""
    with (run_dir / "session_results.csv").open(encoding="utf-8") as f:
        rows: list[dict[str, object]] = []
        for r in csv.DictReader(f):
            row: dict[str, object] = dict(r)
            for k in RESULT_COLUMNS[4:]:
                row[k] = _f(r[k])
            rows.append(row)
    if not rows:
        raise ValueError(f"{run_dir}: session_results.csv boş")
    return rows


def read_main_timelines(
    run_dir: Path,
) -> dict[tuple[str, str], tuple[list[Label], list[Label]]]:
    """(model, oturum) → (referans, tahmin) 1 sn etiket dizileri (`predictions.csv`)."""
    out: dict[tuple[str, str], tuple[list[Label], list[Label]]] = {}
    last: dict[tuple[str, str], int] = {}
    with (run_dir / "predictions.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["model_id"], r["session_id"])
            sec = int(r["second"])
            if sec != last.get(key, -1) + 1:
                raise ValueError(f"{key}: predictions.csv saniyeleri sıralı/boşluksuz değil")
            last[key] = sec
            ref, pred = out.setdefault(key, ([], []))
            ref.append(Label(r["reference"]))
            pred.append(Label(r["predicted"]))
    return out


# --------------------------------------------------------------------------- analizler


def gap_rows(
    timelines: dict[tuple[str, str], tuple[list[Label], list[Label]]],
    thresholds: Sequence[int] = GAP_THRESHOLDS_S,
) -> list[dict[str, object]]:
    """Her eşik için referans ve tahmin aynı kuralla yeniden sayılır."""
    rows = []
    for t in thresholds:
        for (model, sid), (ref, pred) in sorted(timelines.items()):
            e = compare_sessions(ref, pred, min_interruption_s=t)
            pid, _, st = sid.partition("_")
            rows.append(
                {
                    "threshold_s": t,
                    "model_id": model,
                    "test_participant": pid,
                    "session_id": sid,
                    "session_type": st,
                    "ref_interruptions": e.reference.interruption_count,
                    "pred_interruptions": e.predicted.interruption_count,
                    "interruption_abs_error": e.interruption_count_abs_error,
                    "event_tp": e.events.tp,
                    "event_fp": e.events.fp,
                    "event_fn": e.events.fn,
                    "event_f1": None if e.events.f1 is None else round(e.events.f1, 4),
                }
            )
    return rows


def check_gap_matches_main(
    rows: Sequence[dict[str, object]], main: Sequence[dict[str, object]]
) -> None:
    """3 sn eşikle yeniden sayım ana sonuçla aynı olmalı (girdi tutarlılığı denetimi)."""
    base = {
        (r["model_id"], r["session_id"]): r for r in rows if r["threshold_s"] == INTERRUPTION_MIN_S
    }
    for m in main:
        g = base.get((m["model_id"], m["session_id"]))
        if g is None:
            raise ValueError(f"predictions.csv'de yok: {m['model_id']} {m['session_id']}")
        for k in ("ref_interruptions", "pred_interruptions", "event_tp", "event_fp", "event_fn"):
            if float(g[k]) != float(m[k]):  # type: ignore[arg-type]
                raise ValueError(
                    f"{m['model_id']} {m['session_id']} {k}: yeniden sayım {g[k]}, ana sonuç {m[k]}"
                )


def run_variant(
    sessions: Sequence,
    factory: Callable[[], object],
    variant: str,
    log: Callable[[str], None] = print,
) -> list[dict[str, object]]:
    t = time.monotonic()
    rs: list[SessionResult] = run_loso(sessions, factory)  # type: ignore[arg-type]
    sc = [r.macro_f1 for r in rs if r.session_type == PRIMARY and r.macro_f1 is not None]
    mean = statistics.fmean(sc) if sc else float("nan")
    log(f"  {variant} {rs[0].model_id}: {time.monotonic() - t:.0f} sn; senaryo makro-F1 {mean:.3f}")
    return [{"variant": variant, **result_row(r)} for r in rs]


def _check_same_sessions(rows: Sequence[dict[str, object]], main: Sequence[dict[str, object]]):
    got = {r["session_id"] for r in rows}
    exp = {r["session_id"] for r in main}
    if got != exp:
        raise ValueError(
            f"Veri ana çalıştırmayla aynı oturumları içermiyor. Eksik: {sorted(exp - got)}; "
            f"fazla: {sorted(got - exp)}"
        )


# --------------------------------------------------------------------------- özet


def _round(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


def _desc(values: Sequence[float | None]) -> dict[str, object]:
    d = describe(values)
    return {
        "n": d.n,
        "mean": _round(d.mean),
        "ci_low": _round(d.ci_low),
        "ci_high": _round(d.ci_high),
    }


def compare_to_main(
    variant_rows: Sequence[dict[str, object]],
    main_rows: Sequence[dict[str, object]],
    metric: str,
) -> dict[str, object]:
    """Aynı oturumlarda varyant − ana farkı: ortalama, %95 GA, kesin Wilcoxon p."""
    main = {(r["model_id"], r["session_id"]): r[metric] for r in main_rows}
    diffs = []
    for r in variant_rows:
        a, b = r[metric], main.get((r["model_id"], r["session_id"]))
        if a is not None and b is not None:
            diffs.append(float(a) - float(b))  # type: ignore[arg-type]
    w = wilcoxon_signed_rank(diffs) if 0 < len(diffs) <= 20 else None
    return {
        **{f"diff_{k}": v for k, v in _desc(diffs).items()},
        "wilcoxon_p": None if w is None else _round(w.p_two_sided),
    }


def _metrics(rows: Sequence[dict[str, object]]) -> dict[str, object]:
    return {
        "macro_f1": _desc([r["macro_f1"] for r in rows]),  # type: ignore[misc]
        "mean_coverage": _round(_mean([r["coverage"] for r in rows])),
        "mean_belirsiz_ratio": _round(_mean([r["belirsiz_ratio"] for r in rows])),
        "focus_mae_s": _round(_mean([r["focus_abs_error_s"] for r in rows]), 1),
        "mean_event_f1": _round(_mean([r["event_f1"] for r in rows])),
    }


def _mean(values: Sequence[object]) -> float | None:
    vals = [float(v) for v in values if v is not None]  # type: ignore[arg-type]
    return statistics.fmean(vals) if vals else None


def summarize_variants(
    rows: Sequence[dict[str, object]], main_rows: Sequence[dict[str, object]]
) -> list[dict[str, object]]:
    """Varyant × model × oturum türü: ölçümler ve ana sonuca göre makro-F1 farkı."""
    out = []
    keys = sorted({(r["variant"], r["model_id"], r["session_type"]) for r in rows})
    for variant, model, st in keys:
        rs = [
            r
            for r in rows
            if (r["variant"], r["model_id"], r["session_type"]) == (variant, model, st)
        ]
        ms = [r for r in main_rows if (r["model_id"], r["session_type"]) == (model, st)]
        out.append(
            {
                "variant": variant,
                "model_id": model,
                "session_type": st,
                **_metrics(rs),
                "main": _metrics(ms),
                "macro_f1_vs_main": compare_to_main(rs, ms, "macro_f1"),
                "event_f1_vs_main": compare_to_main(rs, ms, "event_f1"),
            }
        )
    return out


def m1_minus_m0(rows: Sequence[dict[str, object]], session_type: str = PRIMARY):
    """Kişi bazlı M1 − M0 senaryo makro-F1 farkı (H3b'nin 3 sn pencere karşılığı)."""
    by = {(r["model_id"], r["session_id"]): r["macro_f1"] for r in rows}
    sids = sorted({r["session_id"] for r in rows if r["session_type"] == session_type})
    diffs = [
        float(by[("M1", s)]) - float(by[("M0", s)])  # type: ignore[arg-type]
        for s in sids
        if by.get(("M1", s)) is not None and by.get(("M0", s)) is not None
    ]
    if not diffs:
        return None
    w = wilcoxon_signed_rank(diffs) if len(diffs) <= 20 else None
    return {**_desc(diffs), "wilcoxon_p": None if w is None else _round(w.p_two_sided)}


def summarize_gap(rows: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    out = []
    for t, model, st in sorted(
        {(r["threshold_s"], r["model_id"], r["session_type"]) for r in rows}
    ):
        rs = [
            r
            for r in rows
            if (r["threshold_s"], r["model_id"], r["session_type"]) == (t, model, st)
        ]
        out.append(
            {
                "threshold_s": t,
                "model_id": model,
                "session_type": st,
                "n_sessions": len(rs),
                "ref_interruptions_total": sum(int(r["ref_interruptions"]) for r in rs),
                "pred_interruptions_total": sum(int(r["pred_interruptions"]) for r in rs),
                "interruption_mae": _round(_mean([r["interruption_abs_error"] for r in rs]), 2),
                "event_f1": _desc([r["event_f1"] for r in rs]),  # type: ignore[misc]
            }
        )
    return out


# --------------------------------------------------------------------------- markdown


def _fmt(x: object, nd: int = 3) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def _ci(d: dict[str, object], prefix: str = "") -> str:
    m, lo, hi = d.get(f"{prefix}mean"), d.get(f"{prefix}ci_low"), d.get(f"{prefix}ci_high")
    if m is None:
        return "—"
    if lo is None:
        return _fmt(m)
    return f"{_fmt(m)} [{_fmt(lo)}, {_fmt(hi)}]"


def _variant_table(summary: Sequence[dict[str, object]], title: str) -> list[str]:
    lines = [
        f"### {title}",
        "",
        "| Varyant | Model | Oturum | Makro-F1 [%95 GA] | Ana | Fark [%95 GA] | Wilcoxon p "
        "| Kapsam | BELIRSIZ | Odak MAE (sn) | Olay F1 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summary:
        main = s["main"]  # type: ignore[index]
        cmp_ = s["macro_f1_vs_main"]  # type: ignore[index]
        lines.append(
            "| {v} | {m} | {st} | {f1} | {mf1} | {d} | {p} | {cov} | {bel} | {mae} | {ev} |".format(
                v=s["variant"],
                m=s["model_id"],
                st=s["session_type"],
                f1=_ci(s["macro_f1"]),  # type: ignore[arg-type]
                mf1=_fmt(main["macro_f1"]["mean"]),  # type: ignore[index]
                d=_ci(cmp_, "diff_"),  # type: ignore[arg-type]
                p=_fmt(cmp_["wilcoxon_p"]),  # type: ignore[index]
                cov=_fmt(s["mean_coverage"]),
                bel=_fmt(s["mean_belirsiz_ratio"]),
                mae=_fmt(s["focus_mae_s"], 1),
                ev=_fmt(s["mean_event_f1"]),
            )
        )
    return [*lines, ""]


def summary_markdown(summary: dict[str, object]) -> str:
    lines = [
        "# Grup çıkarma ve duyarlılık analizleri (P6-04, #61)",
        "",
        f"Ana çalıştırma: `{summary['main_run']}`. Ana sonuçlar değişmez; bu tablolar ektir.",
        "Farklar aynı oturumlarda varyant − ana; GA kişiler üzerinden bootstrap; Wilcoxon kesin ve "
        "keşifsel (çoklu karşılaştırma düzeltmesi yok). Makro-F1 kapsanan saniyelerde.",
        "",
    ]
    if "ablation" in summary:
        lines += _variant_table(summary["ablation"], "1. Grup çıkarma (M1)")  # type: ignore[arg-type]
        lines += [
            "Gruplar: "
            + "; ".join(
                f"`{GROUP_TITLES[g]}` = {len(cols)} sütun" for g, cols in FEATURE_GROUPS.items()
            )
            + f" (toplam {len(FEATURE_NAMES)}). El–telefon sütunları iki grupta da çıkarılır.",
            "",
        ]
    if "gap" in summary:
        lines += [
            "### 2. Kesinti eşiği (model yeniden eğitilmez)",
            "",
            "| Eşik (sn) | Model | Oturum | Ref. kesinti | Tahmin kesinti | Sayı MAE "
            "| Olay F1 [%95 GA] |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for g in summary["gap"]:  # type: ignore[union-attr]
            lines.append(
                f"| {g['threshold_s']}{' (ana)' if g['threshold_s'] == INTERRUPTION_MIN_S else ''}"
                f" | {g['model_id']} | {g['session_type']} | {g['ref_interruptions_total']}"
                f" | {g['pred_interruptions_total']} | {_fmt(g['interruption_mae'], 2)}"
                f" | {_ci(g['event_f1'])} |"
            )
        lines += ["", "Odak süresi ve makro-F1 kesinti eşiğinden etkilenmez.", ""]
    if "window" in summary:
        lines += _variant_table(summary["window"], "3. Pencere uzunluğu 3 sn")  # type: ignore[arg-type]
        h3 = summary.get("window_m1_minus_m0")
        if h3:
            lines += [
                f"M1 − M0 senaryo makro-F1 (3 sn pencere): {_ci(h3)}, "  # type: ignore[arg-type]
                f"Wilcoxon p = {_fmt(h3['wilcoxon_p'])}; ana analizde (2 sn) "  # type: ignore[index]
                f"{_ci(summary['main_m1_minus_m0'])}.",  # type: ignore[arg-type]
                "",
            ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(columns))
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("main_run", type=Path, help="P6-02 ana çalıştırma klasörü (yalnız okunur)")
    ap.add_argument("--features", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    ap.add_argument("--feature-version", default=None)
    ap.add_argument("--out", type=Path, default=None, help="Varsayılan: ana klasörün yanında")
    ap.add_argument("--parts", nargs="+", default=list(PARTS), choices=PARTS)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    t0 = time.monotonic()
    main_run: Path = args.main_run
    main_rows = read_main_results(main_run)
    out_dir = args.out or main_run.parent / f"sensitivity_{datetime.now():%Y%m%d-%H%M%S}"
    out_dir.mkdir(parents=True, exist_ok=False)
    summary: dict[str, object] = {"version": SENSITIVITY_VERSION, "main_run": str(main_run)}
    summary["main_m1_minus_m0"] = m1_minus_m0(main_rows)

    if "gap" in args.parts:
        print("Kesinti eşiği: ana tahminler 2/3/5 sn ile yeniden sayılıyor ...", flush=True)
        rows = gap_rows(read_main_timelines(main_run))
        check_gap_matches_main(rows, main_rows)
        _write_csv(out_dir / "gap_sessions.csv", GAP_COLUMNS, rows)
        summary["gap"] = summarize_gap(rows)

    variant_columns = ("variant", *RESULT_COLUMNS)
    if "ablation" in args.parts:
        sessions, _ = load_dataset(args.features, args.labels, feature_version=args.feature_version)
        print(f"Grup çıkarma: M1 × {len(FEATURE_GROUPS)} grup, LOSO ...", flush=True)
        rows = []
        for group, cols in FEATURE_GROUPS.items():
            rows += run_variant(
                sessions,
                lambda cols=cols: M1RandomForest(drop_features=cols),
                f"-{group}",
            )
        _check_same_sessions(rows, main_rows)
        _write_csv(out_dir / "ablation_sessions.csv", variant_columns, rows)
        m1_main = [r for r in main_rows if r["model_id"] == "M1"]
        summary["ablation"] = summarize_variants(rows, m1_main)

    if "window" in args.parts:
        sessions, _ = load_dataset(
            args.features,
            args.labels,
            feature_version=args.feature_version,
            window_ms=WINDOW_SENSITIVITY_MS,
        )
        print(f"Pencere {WINDOW_SENSITIVITY_MS // 1000} sn: MAJORITY, M0, M1 LOSO ...", flush=True)
        rows = []
        for factory in MODEL_FACTORIES.values():
            rows += run_variant(sessions, factory, f"window_{WINDOW_SENSITIVITY_MS // 1000}s")
        _check_same_sessions(rows, main_rows)
        _write_csv(out_dir / "window_sessions.csv", variant_columns, rows)
        summary["window"] = summarize_variants(rows, main_rows)
        summary["window_m1_minus_m0"] = m1_minus_m0(rows)

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "summary.md").write_text(summary_markdown(summary), encoding="utf-8")
    main_info_path = main_run / "run.json"
    main_info = (
        json.loads(main_info_path.read_text(encoding="utf-8")) if main_info_path.exists() else {}
    )
    run_info = {
        "version": SENSITIVITY_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "main_run": str(main_run),
        "main_run_git_commit": main_info.get("git_commit"),
        "parts": args.parts,
        "feature_groups": FEATURE_GROUPS,
        "gap_thresholds_s": list(GAP_THRESHOLDS_S),
        "main_window_ms": WINDOW_MS,
        "sensitivity_window_ms": WINDOW_SENSITIVITY_MS,
        "elapsed_s": round(time.monotonic() - t0, 1),
    }
    (out_dir / "run.json").write_text(
        json.dumps(run_info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Sonuçlar: {out_dir}  (toplam {time.monotonic() - t0:.0f} sn)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
