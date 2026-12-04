"""Komut satırı: canlı kamerayla yerel prototip (P6-05, #62; H5).

Örnek:
    python -m visual_attention.live --model-path local_data/models/m1.pkl --minutes 20

- Kamera görüntüsü diske yazılmaz ve gösterilmez; yalnız sayısal çıktı üretilir.
- Her saniye bir konsol satırı ve `local_data/live/<oturum>.csv` satırı yazılır.
- Süre dolunca ya da Ctrl+C ile oturum kapanır; özet ekrana ve `<oturum>.summary.json`'a yazılır.
- Yalnız kendi görüntünüzle deneyin; başkasını çekmeyin.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from visual_attention.live.pipeline import LivePipeline, LiveResult, LiveSecond, describe
from visual_attention.methods.model_io import load_model

DEFAULT_LOG_DIR = Path("local_data/live")
CSV_COLUMNS = (
    "second_start_ms",
    "label",
    "reason",
    "frames_in_window",
    "processed_fps",
    "face_detected_ratio",
    "proc_ms_mean",
    "delay_ms",
)


def _r(v: float | None, nd: int = 2) -> float | str:
    return "" if v is None else round(v, nd)


def csv_row(second: LiveSecond) -> dict[str, Any]:
    return {
        "second_start_ms": second.second_start_ms,
        "label": second.prediction.label.value,
        "reason": second.prediction.reason,
        "frames_in_window": second.frames_in_window,
        "processed_fps": _r(second.processed_fps),
        "face_detected_ratio": _r(second.window.face_detected_ratio, 4),
        "proc_ms_mean": _r(second.proc_ms_mean),
        "delay_ms": _r(second.delay_ms, 1),
    }


def run_session(
    frames: Iterable[Any],
    pipeline: LivePipeline,
    *,
    max_seconds: float | None = None,
    on_second: Callable[[LiveSecond], None] | None = None,
) -> tuple[LiveResult, bool]:
    """Kareleri süre dolana, akış bitene ya da Ctrl+C'ye kadar işler.

    Returns:
        (oturum sonucu, Ctrl+C ile mi durduruldu)
    """
    limit_ms = None if max_seconds is None else int(max_seconds * 1000)
    interrupted = False
    try:
        for frame in frames:
            for second in pipeline.feed(frame):
                if on_second is not None:
                    on_second(second)
            if limit_ms is not None and pipeline.predictions_end_ms >= limit_ms:
                break
    except KeyboardInterrupt:
        interrupted = True
    return pipeline.finish(), interrupted


def summary_dict(result: LiveResult, *, interrupted: bool, model_meta: dict[str, Any]) -> dict:
    s = result.summary
    return {
        "session_id": result.session_id,
        "model": {k: model_meta.get(k) for k in ("model_id", "model_version", "purpose")},
        "model_feature_version": model_meta.get("feature_version"),
        "interrupted": interrupted,
        "summary": None
        if s is None
        else {
            "total_seconds": s.total_seconds,
            "valid_seconds": s.valid_seconds,
            "focus_seconds": s.focus_seconds,
            "focus_ratio": None if s.focus_ratio is None else round(s.focus_ratio, 4),
            "interruption_count": s.interruption_count,
            "belirsiz_seconds": s.belirsiz_seconds,
            "belirsiz_ratio": round(s.belirsiz_ratio, 4),
        },
        "h5": result.stats,
    }


def format_summary(d: dict) -> str:
    s, h = d["summary"], d["h5"]
    lines = [f"--- Oturum özeti: {d['session_id']} ---"]
    if s is None:
        lines.append("Karar üretilmedi (oturum 2 sn'den kısa).")
    else:
        focus = "-" if s["focus_ratio"] is None else f"%{100 * s['focus_ratio']:.1f}"
        lines += [
            f"Süre: {s['total_seconds']} sn  |  Odak: {s['focus_seconds']} sn ({focus})",
            f"Kesinti sayısı: {s['interruption_count']}  |  "
            f"BELIRSIZ: %{100 * s['belirsiz_ratio']:.1f}",
        ]
    face = "-" if h["face_ratio"] is None else f"%{100 * h['face_ratio']:.1f}"
    lines += [
        f"İşlenen FPS: {h['processed_fps']}  |  "
        f"Kare işlem süresi (medyan): {h['proc_ms_median']} ms",
        f"Karar gecikmesi (pencere sonu → karar): medyan {h['delay_ms_median']} ms, "
        f"en çok {h['delay_ms_max']} ms; olay → karar en çok +1000 ms",
        f"Yüz tespit oranı: {face}  |  Telefon her {h['phone_every']} karede bir",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model-path", type=Path, required=True, help="save_model ile yazılmış .pkl")
    ap.add_argument("--camera", type=int, default=0, help="OpenCV kamera numarası")
    ap.add_argument("--minutes", type=float, default=None, help="Oturum süresi (boşsa Ctrl+C)")
    ap.add_argument("--phone-every", type=int, default=1, help="Telefon kaç karede bir (B planı 3)")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--models", type=Path, default=Path("models"), help="MediaPipe model klasörü")
    ap.add_argument("--mirrored", action="store_true", help="Görüntü aynalanmışsa")
    ap.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    ap.add_argument("--quiet", action="store_true", help="Saniye satırlarını yazma")
    args = ap.parse_args(argv)

    loaded = load_model(args.model_path)
    if loaded.is_development:
        print("UYARI: Geliştirme modeli (sentetik). Kararlar anlamlı değildir; sonuç değildir.")

    # Ağır bağımlılıklar yalnız canlı çalıştırmada yüklenir (testler ve CI kamerasız).
    from visual_attention.capture import LiveVideoSource
    from visual_attention.features.extractor import FeatureExtractor

    session_id = "LIVE_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    args.log_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.log_dir / f"{session_id}.csv"
    summary_path = args.log_dir / f"{session_id}.summary.json"

    extractor = FeatureExtractor.from_models(args.models, mirrored=args.mirrored)
    model_fv = loaded.meta.get("feature_version")
    if not loaded.is_development and model_fv != extractor.feature_version:
        print(
            f"UYARI: Model {model_fv!r} öznitelik sürümüyle eğitilmiş; canlı çıkarıcı "
            f"{extractor.feature_version!r}."
        )

    source = LiveVideoSource(args.camera, session_id, width=args.width, height=args.height)
    with source, extractor, csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        pipeline = LivePipeline(
            extractor,
            loaded.model,
            session_id,
            phone_every=args.phone_every,
            nominal_fps=source.stats.nominal_fps,
        )
        print(f"Oturum {session_id} başladı. Durdurmak için Ctrl+C.")

        def on_second(second: LiveSecond) -> None:
            writer.writerow(csv_row(second))
            f.flush()
            if not args.quiet:
                print(describe(second), flush=True)

        max_seconds = None if args.minutes is None else args.minutes * 60
        result, interrupted = run_session(
            source.frames(), pipeline, max_seconds=max_seconds, on_second=on_second
        )
        stats = source.stats
    result.stats["camera"] = {
        "width_px": stats.width_px,
        "height_px": stats.height_px,
        "nominal_fps": stats.nominal_fps,
        "measured_fps": None if stats.measured_fps is None else round(stats.measured_fps, 2),
        "frames_read": stats.frames_read,
        "skipped_by_pipeline": stats.skipped_by_pipeline,
        "read_errors": stats.read_errors,
    }
    d = summary_dict(result, interrupted=interrupted, model_meta=loaded.meta)
    summary_path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    print(format_summary(d))
    print(f"Günlük: {csv_path}\nÖzet: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
