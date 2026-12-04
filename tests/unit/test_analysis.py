"""Sonuç analizi ve istatistik testleri (P6-03, #60)."""

import csv
import json

import pytest

from visual_attention.analysis import bootstrap_ci, describe, wilcoxon_signed_rank
from visual_attention.analysis import report as rep


def test_wilcoxon_matches_reference_values():
    # 10 pozitif fark: kesin iki yönlü p = 2 / 2^10
    w = wilcoxon_signed_rank([0.4, 0.5, 0.6, 0.3, 0.45, 0.35, 0.55, 0.38, 0.41, 0.52])
    assert w.n_nonzero == 10 and w.w_plus == 55
    assert w.p_two_sided == pytest.approx(0.001953125)
    # Eşitlik ve sıfır içeren örnek (scipy.stats.wilcoxon ile aynı: 0.140625)
    w2 = wilcoxon_signed_rank([1, -2, 3, 3, -1, 4, 0, 5])
    assert w2.n_nonzero == 7 and w2.w_plus == 23.5
    assert w2.p_two_sided == pytest.approx(0.140625)
    assert wilcoxon_signed_rank([0, 0]).p_two_sided is None


def test_bootstrap_is_deterministic_and_brackets_mean():
    vals = [0.9, 0.95, 0.8, 0.99, 0.85, 0.97]
    a, b = bootstrap_ci(vals), bootstrap_ci(vals)
    assert a == b
    lo, hi = a
    assert lo <= sum(vals) / len(vals) <= hi
    assert bootstrap_ci([1.0]) is None
    d = describe([1.0, None, 3.0])
    assert d.n == 2 and d.mean == 2.0 and d.median == 2.0


def _write_run(tmp_path, m1_f1, m0_f1, focus_err):
    run = tmp_path / "20261203-000000"
    run.mkdir()
    cols = ["model_id", "test_participant", "session_id", "session_type", "macro_f1",
            "coverage", "belirsiz_ratio", "focus_abs_error_s", "event_tp", "event_fp",
            "event_fn", "event_f1", "ref_interruptions", "pred_interruptions"]
    with (run / "session_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for i, (a, b, e) in enumerate(zip(m1_f1, m0_f1, focus_err, strict=True)):
            p = f"P9{i:02d}"
            for model, f1, cov in (("M1", a, 0.9), ("M0", b, 0.7), ("MAJORITY", 0.3, 1.0)):
                w.writerow({
                    "model_id": model, "test_participant": p, "session_id": f"{p}_SCENARIO",
                    "session_type": "SCENARIO", "macro_f1": f1, "coverage": cov,
                    "belirsiz_ratio": 1 - cov, "focus_abs_error_s": e, "event_tp": 5,
                    "event_fp": 1, "event_fn": 1, "event_f1": 0.8333,
                    "ref_interruptions": 6, "pred_interruptions": 6,
                })
    with (run / "predictions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model_id", "session_id", "second", "reference", "predicted"])
        for i in range(len(m1_f1)):
            sid = f"P9{i:02d}_SCENARIO"
            for model in ("M1", "M0", "MAJORITY"):
                for s, (ref, pred) in enumerate(
                    [("MATERYAL", "MATERYAL"), ("TELEFON", "TELEFON"), ("DIS_YON", "BELIRSIZ"),
                     ("GECIS", "MATERYAL")]
                ):
                    w.writerow([model, sid, s, ref, pred])
    return run


def test_report_end_to_end(tmp_path, capsys):
    run = _write_run(
        tmp_path,
        m1_f1=[0.98, 0.97, 0.99, 0.95, 0.96],
        m0_f1=[0.50, 0.55, 0.45, 0.60, 0.52],
        focus_err=[10, 20, 30, 40, 500],
    )
    assert rep.main([str(run)]) == 0
    out = run / "report"
    data = json.loads((out / "hypotheses.json").read_text(encoding="utf-8"))
    h = {x["id"]: x for x in data["hypotheses"]}
    assert h["H3a_m1_macro_f1"]["met"] is True
    assert h["H3b_m1_minus_m0"]["met"] is True
    assert h["H3b_m1_minus_m0"]["wilcoxon_p_two_sided"] == pytest.approx(0.0625)
    # Odak hatası: ortalama 120 > 60 → karşılanmadı; tek kişi çıkarılınca en düşük 25
    assert h["H4a_focus_mae_s"]["met"] is False
    assert h["H4a_focus_mae_s"]["leave_one_out"]["min_mean"] == 25.0
    assert h["H4a_focus_mae_s"]["leave_one_out"]["min_when_excluded"] == "P904"
    assert h["H4b_event_f1"]["pooled_event_f1"] == pytest.approx(0.8333, abs=1e-3)
    # BELIRSIZ hata sayılan F1: referans ana sınıflar M/T/D; D → BELIRSIZ hatalı
    assert h["H3a_m1_macro_f1"]["strict_macro_f1_mean"] == pytest.approx(2 / 3, abs=1e-3)

    with (out / "confusion_M1_SCENARIO.csv").open(encoding="utf-8") as f:
        rows = {r[0]: r[1:] for r in csv.reader(f)}
    assert rows["DIS_YON"][rep.LABEL_ORDER.index("BELIRSIZ")] == "5"
    assert (out / "f1_by_person.svg").read_text(encoding="utf-8").startswith("<svg")
    md = (out / "summary.md").read_text(encoding="utf-8")
    assert "Hipotezler" in md and "Wilcoxon" in md
    assert "Rapor klasörü" in capsys.readouterr().out
