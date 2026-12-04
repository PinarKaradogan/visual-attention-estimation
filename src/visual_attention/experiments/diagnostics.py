"""P02 incelemesi ve yüz kaybı: keşif amaçlı tanı tabloları (P6-04, #61).

Kullanım (proje klasöründe, .venv etkin, PYTHONPATH=src):
    python -m visual_attention.experiments.diagnostics local_data/results/<ana çalıştırma>

Ana sonuç değişmez, hiçbir kişi çıkarılmaz; tablolar keşif amaçlıdır ve nedensellik iddia
etmez. Yalnız toplu sayılar yazılır (görüntü yok).

Tablolar (`<ana çalıştırma>/report/` altına):
- A `diagnostics_face_by_class.csv`: kişi × oturum türü × pencere eğitim etiketi
  (MATERYAL/TELEFON/DIS_YON) için pencere sayısı ve ortalama `face_detected_ratio`.
- B `diagnostics_feature_shift.csv`: senaryo oturumlarının MATERYAL pencerelerinde her kişinin
  öznitelik ortancası; her kişi için kalan kişiler referans alınarak sağlam z
  (z = (kişi − ref. ortanca) / (ref. IQR / 1,349)). `diagnostics_feature_shift_top.csv`:
  kişi başına |z| en büyük 5 öznitelik.
- C `diagnostics_belirsiz_by_class.csv`: M1'in senaryo oturumlarında kişi × referans sınıfı
  BELIRSIZ oranı (`predictions.csv`'den).
- `diagnostics.md`: üç tablonun özeti.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from visual_attention.experiments.data import DEFAULT_LABELS, load_dataset
from visual_attention.methods import SessionData
from visual_attention.storage import DEFAULT_ROOT

DIAGNOSTICS_VERSION = "diag-0.1.0"
CLASSES = ("MATERYAL", "TELEFON", "DIS_YON")
PRIMARY = "SCENARIO"
IQR_TO_SD = 1.349
TOP_K = 5

SHIFT_FEATURES: tuple[str, ...] = (
    "face_detected_ratio",
    "head_yaw_deg_mean",
    "abs_head_yaw_deg_mean",
    "head_pitch_deg_mean",
    "head_roll_deg_mean",
    "eye_aspect_ratio_left_mean",
    "eye_aspect_ratio_right_mean",
    "hand_detected_ratio",
    "hand_count_mean",
    "phone_visible_ratio",
    "phone_score_mean",
    "hand_phone_overlap_ratio",
)
"""Tablo B öznitelikleri (M1 `FEATURE_NAMES` adlarıyla)."""

NOTE = "Keşif amaçlıdır, nedensellik iddia etmez; ana sonuç değişmez, P02 çıkarılmaz."


# --------------------------------------------------------------------------- yardımcılar


def _window_value(w, name: str) -> float | None:
    if name == "face_detected_ratio":
        v = w.face_detected_ratio
    elif name == "abs_head_yaw_deg_mean":
        yaw = w.aggregates.get("head_yaw_deg_mean")
        v = None if yaw is None else abs(yaw)
    else:
        v = w.aggregates.get(name)
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def _quartiles(values: Sequence[float]) -> tuple[float, float, float]:
    if len(values) == 1:
        return values[0], values[0], values[0]
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3


def robust_z(value: float | None, reference: Iterable[float | None]) -> dict[str, float | None]:
    """Referansa göre sağlam z: (değer − ortanca) / (IQR / 1,349). IQR 0 ise z tanımsız."""
    ref = sorted(v for v in reference if v is not None)
    if value is None or len(ref) < 2:
        return {"ref_median": None, "ref_iqr": None, "z": None}
    q1, med, q3 = _quartiles(ref)
    iqr = q3 - q1
    z = None if iqr <= 0 else (value - med) / (iqr / IQR_TO_SD)
    return {"ref_median": med, "ref_iqr": iqr, "z": z}


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


# --------------------------------------------------------------------------- tablolar


def face_by_class(sessions: Sequence[SessionData]) -> list[dict[str, object]]:
    """Tablo A: kişi × oturum türü × eğitim etiketi; geçerli pencerelerde yüz oranı."""
    acc: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for s in sessions:
        for w in s.windows:
            lab = None if w.train_label is None else w.train_label.value
            if lab in CLASSES and w.is_valid and w.face_detected_ratio is not None:
                acc[(s.participant_id, s.session_type, lab)].append(w.face_detected_ratio)
    rows = []
    for (pid, st, lab), vals in sorted(acc.items()):
        rows.append(
            {
                "participant": pid,
                "session_type": st,
                "train_label": lab,
                "n_windows": len(vals),
                "mean_face_ratio": _r(statistics.fmean(vals)),
                "share_face_below_0_5": _r(sum(v < 0.5 for v in vals) / len(vals)),
            }
        )
    return rows


def person_medians(
    sessions: Sequence[SessionData],
    features: Sequence[str] = SHIFT_FEATURES,
    *,
    label: str = "MATERYAL",
    session_type: str = PRIMARY,
) -> dict[str, dict[str, float | None]]:
    """Kişi → öznitelik → ortanca (yalnız verilen etiket ve oturum türündeki pencereler)."""
    vals: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for s in sessions:
        if s.session_type != session_type:
            continue
        for w in s.windows:
            if w.train_label is None or w.train_label.value != label or not w.is_valid:
                continue
            for f in features:
                v = _window_value(w, f)
                if v is not None:
                    vals[s.participant_id][f].append(v)
    return {
        pid: {f: (statistics.median(by_f[f]) if by_f.get(f) else None) for f in features}
        for pid, by_f in sorted(vals.items())
    }


def feature_shift(
    medians: dict[str, dict[str, float | None]],
    features: Sequence[str] = SHIFT_FEATURES,
) -> list[dict[str, object]]:
    """Tablo B: her kişi kalan kişilere göre (bir kişi dışarıda) sağlam z."""
    rows = []
    for pid, own in medians.items():
        for f in features:
            ref = [m[f] for q, m in medians.items() if q != pid]
            rz = robust_z(own[f], ref)
            rows.append(
                {
                    "participant": pid,
                    "feature": f,
                    "value": _r(own[f]),
                    "ref_median": _r(rz["ref_median"]),
                    "ref_iqr": _r(rz["ref_iqr"]),
                    "robust_z": _r(rz["z"], 2),
                }
            )
    return rows


def top_shifts(rows: Sequence[dict[str, object]], k: int = TOP_K) -> list[dict[str, object]]:
    """Kişi başına |z| en büyük k öznitelik (z tanımsız olanlar atlanır)."""
    by_p: dict[str, list[dict[str, object]]] = defaultdict(list)
    for r in rows:
        if r["robust_z"] is not None:
            by_p[str(r["participant"])].append(r)
    out = []
    for pid in sorted(by_p):
        ranked = sorted(by_p[pid], key=lambda r: -abs(float(r["robust_z"])))[:k]  # type: ignore[arg-type]
        for rank, r in enumerate(ranked, start=1):
            out.append({"rank": rank, **r})
    return out


def max_abs_z(rows: Sequence[dict[str, object]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r["robust_z"] is not None:
            p = str(r["participant"])
            out[p] = max(out.get(p, 0.0), abs(float(r["robust_z"])))  # type: ignore[arg-type]
    return out


def belirsiz_by_class(
    predictions_csv: Path, model_id: str = "M1", session_type: str = PRIMARY
) -> list[dict[str, object]]:
    """Tablo C: referans sınıfına göre M1 BELIRSIZ oranı (saniye)."""
    n: dict[tuple[str, str], int] = defaultdict(int)
    bel: dict[tuple[str, str], int] = defaultdict(int)
    with predictions_csv.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pid, _, st = r["session_id"].partition("_")
            if r["model_id"] != model_id or st != session_type or r["reference"] not in CLASSES:
                continue
            key = (pid, r["reference"])
            n[key] += 1
            bel[key] += r["predicted"] == "BELIRSIZ"
    return [
        {
            "participant": pid,
            "reference": lab,
            "seconds": n[(pid, lab)],
            "belirsiz_seconds": bel[(pid, lab)],
            "belirsiz_ratio": _r(bel[(pid, lab)] / n[(pid, lab)]),
        }
        for pid, lab in sorted(n)
    ]


# --------------------------------------------------------------------------- markdown


def _fmt(x: object, nd: int = 3) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def _pivot(rows, row_key, col_key, val_key, cols, filt=lambda r: True):
    table: dict[str, dict[str, object]] = defaultdict(dict)
    for r in rows:
        if filt(r):
            table[str(r[row_key])][str(r[col_key])] = r[val_key]
    return {k: [table[k].get(c) for c in cols] for k in sorted(table)}


def summary_markdown(
    face_rows: Sequence[dict[str, object]],
    shift_rows: Sequence[dict[str, object]],
    bel_rows: Sequence[dict[str, object]],
    main_run: str,
    focus: str = "P02",
) -> str:
    lines = [
        "# P02 incelemesi ve yüz kaybı (P6-04, #61)",
        "",
        f"Ana çalıştırma: `{main_run}`. {NOTE}",
        "",
        "## A. Yüz bulma oranı — senaryo, pencere eğitim etiketine göre (ortalama)",
        "",
        "| Kişi | MATERYAL | TELEFON | DIS_YON | MATERYAL pencere |",
        "| --- | --- | --- | --- | --- |",
    ]
    face = _pivot(
        face_rows, "participant", "train_label", "mean_face_ratio", CLASSES,
        lambda r: r["session_type"] == PRIMARY,
    )  # fmt: skip
    nwin = _pivot(
        face_rows, "participant", "train_label", "n_windows", ("MATERYAL",),
        lambda r: r["session_type"] == PRIMARY,
    )  # fmt: skip
    for pid, vals in face.items():
        lines.append(
            f"| {pid} | " + " | ".join(_fmt(v) for v in vals) + f" | {_fmt(nwin[pid][0])} |"
        )

    lines += [
        "",
        "## B. MATERYAL pencerelerinde dağılım farkı (senaryo; bir kişi dışarıda, sağlam z)",
        "",
        "Her kişinin en büyük |z|'si (kişiyi kalan kişilerle karşılaştırır):",
        "",
        "| Kişi | en büyük \\|z\\| | öznitelik |",
        "| --- | --- | --- |",
    ]
    tops = top_shifts(shift_rows)
    first = {str(r["participant"]): r for r in tops if r["rank"] == 1}
    for pid in sorted(first):
        r = first[pid]
        lines.append(f"| {pid} | {_fmt(abs(float(r['robust_z'])), 1)} | `{r['feature']}` |")  # type: ignore[arg-type]
    focus_rows = [r for r in tops if r["participant"] == focus]
    if focus_rows:
        lines += [
            "",
            f"{focus} için |z| en büyük {TOP_K} öznitelik:",
            "",
            f"| # | Öznitelik | {focus} | Diğerlerinin ortancası | IQR | z |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in focus_rows:
            lines.append(
                f"| {r['rank']} | `{r['feature']}` | {_fmt(r['value'])} | {_fmt(r['ref_median'])}"
                f" | {_fmt(r['ref_iqr'])} | {_fmt(r['robust_z'], 1)} |"
            )

    lines += [
        "",
        "## C. M1 BELIRSIZ oranı — senaryo, referans sınıfına göre (saniye)",
        "",
        "| Kişi | MATERYAL | TELEFON | DIS_YON | BELIRSIZ sn (toplam) |",
        "| --- | --- | --- | --- | --- |",
    ]
    ratio = _pivot(bel_rows, "participant", "reference", "belirsiz_ratio", CLASSES)
    secs = _pivot(bel_rows, "participant", "reference", "belirsiz_seconds", CLASSES)
    for pid, vals in ratio.items():
        total = sum(int(v) for v in secs[pid] if v is not None)
        lines.append(f"| {pid} | " + " | ".join(_fmt(v) for v in vals) + f" | {total} |")
    lines += ["", f"_{NOTE}_", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI


def _write_csv(path: Path, rows: Sequence[dict[str, object]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("main_run", type=Path, help="P6-02 ana çalıştırma klasörü")
    ap.add_argument("--features", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    ap.add_argument("--feature-version", default=None)
    ap.add_argument("--focus", default="P02", help="Özetlenecek kişi")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    predictions = args.main_run / "predictions.csv"
    if not predictions.exists():
        raise FileNotFoundError(f"{predictions} yok; önce experiments.run çalıştırın")
    sessions, _ = load_dataset(args.features, args.labels, feature_version=args.feature_version)
    out = args.main_run / "report"
    out.mkdir(parents=True, exist_ok=True)

    face_rows = face_by_class(sessions)
    shift_rows = feature_shift(person_medians(sessions))
    bel_rows = belirsiz_by_class(predictions)
    _write_csv(out / "diagnostics_face_by_class.csv", face_rows)
    _write_csv(out / "diagnostics_feature_shift.csv", shift_rows)
    _write_csv(out / "diagnostics_feature_shift_top.csv", top_shifts(shift_rows))
    _write_csv(out / "diagnostics_belirsiz_by_class.csv", bel_rows)
    md = summary_markdown(face_rows, shift_rows, bel_rows, str(args.main_run), args.focus)
    (out / "diagnostics.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"Tablolar: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
