"""Sonuçlar ve istatistik (P6-03, #60): H3/H4 tablosu, M1–M0 karşılaştırması, karışıklık matrisi.

Kullanım (proje klasöründe, .venv etkin):
    set PYTHONPATH=src
    python -m visual_attention.analysis.report local_data\\results\\<çalıştırma>

Girdi: P6-02 çıktıları (`session_results.csv`, `predictions.csv`). Çıktı: `<çalıştırma>/report/`.

Kurallar (v5 §2.7):
- Analiz birimi kişidir. Hipotez kararları senaryolu oturumlarda verilir (her kişinin bir
  oturumu); serbest oturumlar betimsel raporlanır.
- Makro-F1 iki biçimde raporlanır: (a) kapsanan saniyelerde (BELIRSIZ tahminler hariç,
  kapsam ayrıca verilir) ve (b) BELIRSIZ hata sayılarak. Hipotez kararı (a) ile verilir,
  (b) yanıltıcı yorumu önlemek için yanında gösterilir.
- Güven aralığı: kişiler üzerinden %95 yüzdelik bootstrap (10.000, sabit tohum).
- M1–M0: kişi bazlı farkların ortalaması, bootstrap GA ve kesin Wilcoxon işaretli sıra testi.
- Duyarlılık: her kişi tek tek çıkarıldığında ortalamanın aralığı ve ortanca. Ana sonuç
  her zaman bütün kişilerle verilir; hiçbir kişi sonuçtan çıkarılmaz.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from visual_attention.analysis.stats import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    describe,
    wilcoxon_signed_rank,
)
from visual_attention.core.labels import Label
from visual_attention.methods.scoring import macro_f1

REPORT_VERSION = "rep-0.1.0"
PRIMARY = "SCENARIO"
MODELS = ("MAJORITY", "M0", "M1")
LABEL_ORDER = ("MATERYAL", "TELEFON", "DIS_YON", "GECIS", "BELIRSIZ")

THRESHOLDS = {
    "H3a_m1_macro_f1": 0.70,
    "H3b_m1_minus_m0": 0.05,
    "H4a_focus_mae_s": 60.0,
    "H4b_event_f1": 0.60,
    "H5_offline_belirsiz_ratio": 0.15,
}


def _f(x: str) -> float | None:
    return None if x in ("", "None") else float(x)


def load_session_results(path: Path) -> list[dict[str, object]]:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        row: dict[str, object] = dict(r)
        for k in r:
            if k not in ("model_id", "test_participant", "session_id", "session_type"):
                row[k] = _f(r[k])
        out.append(row)
    return out


def strict_f1_by_session(path: Path) -> dict[tuple[str, str], float | None]:
    """BELIRSIZ tahmini hata sayan makro-F1 (model, oturum) için."""
    seqs: dict[tuple[str, str], tuple[list[Label], list[Label]]] = defaultdict(
        lambda: ([], [])
    )
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref, pred = seqs[(r["model_id"], r["session_id"])]
            ref.append(Label(r["reference"]))
            pred.append(Label(r["predicted"]))
    return {k: macro_f1(ref, pred, covered_only=False) for k, (ref, pred) in seqs.items()}


def confusion(path: Path, model: str, session_type: str) -> dict[str, Counter[str]]:
    table: dict[str, Counter[str]] = {lab: Counter() for lab in LABEL_ORDER}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["model_id"] == model and r["session_id"].endswith(f"_{session_type}"):
                table[r["reference"]][r["predicted"]] += 1
    return table


def _round(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(x, nd)


def _desc_dict(values: Sequence[float | None]) -> dict[str, object]:
    items = asdict(describe(values)).items()
    return {k: (_round(v) if isinstance(v, float) else v) for k, v in items}


def leave_one_out(values: dict[str, float | None]) -> dict[str, object]:
    """Her kişi çıkarıldığında ortalama; en çok etkileyen kişiyi gösterir."""
    vals = {p: v for p, v in values.items() if v is not None}
    if len(vals) < 3:
        return {}
    means = {
        p: statistics.fmean(v for q, v in vals.items() if q != p) for p in vals
    }
    lo_p = min(means, key=means.__getitem__)
    hi_p = max(means, key=means.__getitem__)
    return {
        "min_mean": _round(means[lo_p]),
        "min_when_excluded": lo_p,
        "max_mean": _round(means[hi_p]),
        "max_when_excluded": hi_p,
    }


def per_person(
    rows: list[dict[str, object]], strict: dict[tuple[str, str], float | None], st: str
) -> dict[str, dict[str, dict[str, object]]]:
    """model → kişi → ölçümler (verilen oturum türü)."""
    out: dict[str, dict[str, dict[str, object]]] = defaultdict(dict)
    for r in rows:
        if r["session_type"] != st:
            continue
        m, p = str(r["model_id"]), str(r["test_participant"])
        out[m][p] = {**r, "strict_macro_f1": strict.get((m, str(r["session_id"])))}
    return out


def _metric(table: dict[str, dict[str, object]], key: str) -> dict[str, float | None]:
    return {p: v.get(key) for p, v in sorted(table.items())}  # type: ignore[misc]


def hypotheses(pp: dict[str, dict[str, dict[str, object]]]) -> list[dict[str, object]]:
    m1, m0 = pp.get("M1", {}), pp.get("M0", {})
    rows: list[dict[str, object]] = []

    def add(hid: str, desc: str, values: dict[str, float | None], higher: bool,
            extra: dict[str, object] | None = None) -> None:
        d = describe(list(values.values()))
        thr = THRESHOLDS[hid]
        met = None if d.mean is None else (d.mean >= thr if higher else d.mean <= thr)
        rows.append(
            {
                "id": hid,
                "description": desc,
                "threshold": ("≥ " if higher else "≤ ") + str(thr),
                "n": d.n,
                "mean": _round(d.mean),
                "ci95_low": _round(d.ci_low),
                "ci95_high": _round(d.ci_high),
                "median": _round(d.median),
                "met": met,
                **(extra or {}),
                "leave_one_out": leave_one_out(values),
            }
        )

    strict_m1 = describe(list(_metric(m1, "strict_macro_f1").values())).mean
    cov_m1 = describe(list(_metric(m1, "coverage").values())).mean
    add("H3a_m1_macro_f1", "M1 makro-F1 (kapsanan saniyeler)", _metric(m1, "macro_f1"), True,
        {"strict_macro_f1_mean": _round(strict_m1), "coverage_mean": _round(cov_m1)})
    common = sorted(set(m1) & set(m0))
    diffs = {
        p: (m1[p]["macro_f1"] - m0[p]["macro_f1"])  # type: ignore[operator]
        if m1[p]["macro_f1"] is not None and m0[p]["macro_f1"] is not None else None
        for p in common
    }
    w = wilcoxon_signed_rank([d for d in diffs.values() if d is not None])
    strict_diffs = [
        m1[p]["strict_macro_f1"] - m0[p]["strict_macro_f1"]  # type: ignore[operator]
        for p in common
        if m1[p]["strict_macro_f1"] is not None and m0[p]["strict_macro_f1"] is not None
    ]
    add("H3b_m1_minus_m0", "M1 − M0 makro-F1 farkı (kişi bazlı)", diffs, True,
        {"wilcoxon_w_plus": w.w_plus, "wilcoxon_n": w.n_nonzero,
         "wilcoxon_p_two_sided": _round(w.p_two_sided),
         "strict_diff_mean": _round(describe(strict_diffs).mean)})
    add("H4a_focus_mae_s", "M1 odak süresi mutlak hatası (sn)", _metric(m1, "focus_abs_error_s"),
        False)
    tp = sum(v["event_tp"] or 0 for v in m1.values())  # type: ignore[misc]
    fp = sum(v["event_fp"] or 0 for v in m1.values())  # type: ignore[misc]
    fn = sum(v["event_fn"] or 0 for v in m1.values())  # type: ignore[misc]
    pooled = 2 * tp / (2 * tp + fp + fn) if (tp + fp + fn) else None
    add("H4b_event_f1", "M1 kesinti olayı F1 (±2 sn)", _metric(m1, "event_f1"), True,
        {"pooled_event_f1": _round(pooled), "pooled_tp_fp_fn": [tp, fp, fn]})
    add("H5_offline_belirsiz_ratio", "M1 BELIRSIZ oranı (çevrimdışı; H5 canlı testte)",
        _metric(m1, "belirsiz_ratio"), False)
    return rows


def _fmt(x: object, nd: int = 3) -> str:
    if x is None:
        return "–"
    if isinstance(x, bool):
        return "✅" if x else "❌"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def svg_bars(title: str, series: dict[str, dict[str, float | None]], ymax: float) -> str:
    """Bağımlılıksız basit gruplu çubuk grafik (kişi × model)."""
    persons = sorted({p for s in series.values() for p in s})
    models = list(series)
    colors = ["#9aa5b1", "#4a7bd0", "#e08a3c"]
    w, h, left, bottom, top = 760, 320, 50, 40, 40
    plot_w, plot_h = w - left - 20, h - bottom - top
    group = plot_w / max(1, len(persons))
    bar = group * 0.8 / max(1, len(models))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        'font-family="sans-serif" font-size="11">',
        f'<text x="{w / 2}" y="20" text-anchor="middle" font-size="14">{title}</text>',
    ]
    for t in range(6):
        val = ymax * t / 5
        y = top + plot_h - plot_h * t / 5
        parts.append(f'<line x1="{left}" y1="{y}" x2="{w - 20}" y2="{y}" stroke="#ddd"/>')
        parts.append(f'<text x="{left - 6}" y="{y + 4}" text-anchor="end">{val:g}</text>')
    for i, p in enumerate(persons):
        x0 = left + i * group + group * 0.1
        for j, m in enumerate(models):
            v = series[m].get(p)
            if v is None:
                continue
            bh = plot_h * min(v, ymax) / ymax
            parts.append(
                f'<rect x="{x0 + j * bar:.1f}" y="{top + plot_h - bh:.1f}" width="{bar:.1f}" '
                f'height="{bh:.1f}" fill="{colors[j % len(colors)]}"><title>{m} {p}: '
                f'{v:.3f}</title></rect>'
            )
        parts.append(
            f'<text x="{left + i * group + group / 2}" y="{h - bottom + 16}" '
            f'text-anchor="middle">{p}</text>'
        )
    for j, m in enumerate(models):
        parts.append(
            f'<rect x="{left + j * 90}" y="{h - 14}" width="10" height="10" '
            f'fill="{colors[j % len(colors)]}"/>'
            f'<text x="{left + j * 90 + 14}" y="{h - 5}">{m}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def write_report(results_dir: Path) -> Path:
    rows = load_session_results(results_dir / "session_results.csv")
    strict = strict_f1_by_session(results_dir / "predictions.csv")
    out = results_dir / "report"
    out.mkdir(exist_ok=True)

    types = sorted({str(r["session_type"]) for r in rows})
    pp_by_type = {st: per_person(rows, strict, st) for st in types}
    hyp = hypotheses(pp_by_type[PRIMARY])

    # Kişi tablosu (tüm oturumlar)
    cols = ["session_type", "test_participant", "model_id", "macro_f1", "strict_macro_f1",
            "coverage", "belirsiz_ratio", "focus_abs_error_s", "event_f1",
            "ref_interruptions", "pred_interruptions"]
    with (out / "person_table.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        for st, pp in pp_by_type.items():
            for m in MODELS:
                for _, v in sorted(pp.get(m, {}).items()):
                    strict_v = v["strict_macro_f1"]
                    wr.writerow({**v, "strict_macro_f1": _round(strict_v),  # type: ignore[arg-type]
                                 "session_type": st})

    # Betimsel özet (model × tür × ölçüm)
    desc: dict[str, object] = {}
    for st, pp in pp_by_type.items():
        for m in MODELS:
            t = pp.get(m, {})
            desc[f"{m}/{st}"] = {
                k: _desc_dict(list(_metric(t, k).values()))
                for k in ("macro_f1", "strict_macro_f1", "coverage", "belirsiz_ratio",
                          "focus_abs_error_s", "event_f1")
            }

    conf = {m: confusion(results_dir / "predictions.csv", m, PRIMARY) for m in ("M0", "M1")}
    for m, table in conf.items():
        with (out / f"confusion_{m}_{PRIMARY}.csv").open("w", newline="", encoding="utf-8") as f:
            wr2 = csv.writer(f)
            wr2.writerow(["reference\\predicted", *LABEL_ORDER])
            for ref in LABEL_ORDER:
                wr2.writerow([ref, *(table[ref][p] for p in LABEL_ORDER)])

    pp = pp_by_type[PRIMARY]
    (out / "f1_by_person.svg").write_text(
        svg_bars("Senaryo: kişi bazlı makro-F1 (kapsanan saniyeler)",
                 {m: _metric(pp.get(m, {}), "macro_f1") for m in MODELS}, 1.0),
        encoding="utf-8",
    )
    (out / "coverage_by_person.svg").write_text(
        svg_bars("Senaryo: kişi bazlı kapsam", {m: _metric(pp.get(m, {}), "coverage")
                                                 for m in ("M0", "M1")}, 1.0),
        encoding="utf-8",
    )

    meta = {
        "report_version": REPORT_VERSION,
        "source_run": results_dir.name,
        "primary_session_type": PRIMARY,
        "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED, "level": 0.95},
        "thresholds": THRESHOLDS,
    }
    (out / "hypotheses.json").write_text(
        json.dumps({"meta": meta, "hypotheses": hyp, "describe": desc}, ensure_ascii=False,
                   indent=2, default=str),
        encoding="utf-8",
    )
    (out / "summary.md").write_text(summary_markdown(hyp, desc, conf, meta), encoding="utf-8")
    return out


def summary_markdown(
    hyp: list[dict[str, object]],
    desc: dict[str, object],
    conf: dict[str, dict[str, Counter[str]]],
    meta: dict[str, object],
) -> str:
    lines = [
        "# Sonuçlar ve istatistik (P6-03)",
        "",
        f"Kaynak çalıştırma: `{meta['source_run']}` · Birim: kişi · Hipotez kararları "
        f"{PRIMARY} oturumlarında · %95 bootstrap GA ({BOOTSTRAP_RESAMPLES} yeniden örnekleme).",
        "",
        "## Hipotezler",
        "",
        "| Hipotez | Eşik | Ortalama | %95 GA | Ortanca | Karşılandı | Not |",
        "|---|---|---|---|---|---|---|",
    ]
    for h in hyp:
        note = []
        if "coverage_mean" in h:
            note.append(f"kapsam {_fmt(h['coverage_mean'])}; BELIRSIZ hata sayılınca "
                        f"{_fmt(h['strict_macro_f1_mean'])}")
        if "wilcoxon_p_two_sided" in h:
            note.append(f"Wilcoxon p = {_fmt(h['wilcoxon_p_two_sided'], 4)} "
                        f"(n = {h['wilcoxon_n']})")
        if "pooled_event_f1" in h:
            note.append(f"birleşik olay F1 {_fmt(h['pooled_event_f1'])}")
        loo = h.get("leave_one_out") or {}
        if loo:
            note.append(f"tek kişi çıkarılınca {_fmt(loo['min_mean'])}–{_fmt(loo['max_mean'])} "
                        f"({loo['min_when_excluded']}/{loo['max_when_excluded']})")
        lines.append(
            f"| {h['description']} | {h['threshold']} | {_fmt(h['mean'])} | "
            f"{_fmt(h['ci95_low'])}–{_fmt(h['ci95_high'])} | {_fmt(h['median'])} | "
            f"{_fmt(h['met'])} | {'; '.join(note)} |"
        )
    lines += ["", "## Model × oturum türü (ortalama ± SS)", "",
              "| Model/tür | Makro-F1 | F1 (BELIRSIZ hata) | Kapsam | BELIRSIZ | "
              "Odak MAE (sn) | Olay F1 |",
              "|---|---|---|---|---|---|---|"]
    for key, d in desc.items():
        cells = []
        for k in ("macro_f1", "strict_macro_f1", "coverage", "belirsiz_ratio",
                  "focus_abs_error_s", "event_f1"):
            s = d[k]  # type: ignore[index]
            cells.append(f"{_fmt(s['mean'])} ± {_fmt(s['sd'])}")
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    for m, table in conf.items():
        lines += ["", f"## Karışıklık matrisi — {m}, {PRIMARY} "
                  "(satır: referans, sütun: tahmin; saniye)", "",
                  "| | " + " | ".join(LABEL_ORDER) + " |", "|---" * (len(LABEL_ORDER) + 1) + "|"]
        for ref in LABEL_ORDER:
            lines.append(f"| {ref} | " + " | ".join(str(table[ref][p]) for p in LABEL_ORDER) + " |")
    lines += ["", "Grafikler: `f1_by_person.svg`, `coverage_by_person.svg`.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("results_dir", type=Path, help="P6-02 çalıştırma klasörü")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = write_report(args.results_dir)
    print((out / "summary.md").read_text(encoding="utf-8"))
    print(f"Rapor klasörü: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
