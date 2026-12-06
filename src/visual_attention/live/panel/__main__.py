"""Sunum paneli: canlı kararlar ve toplu sonuçlar tarayıcıda (yalnız bu bilgisayarda).

Örnekler (proje klasöründe, .venv etkin, set PYTHONPATH=src):
    python -m visual_attention.live.panel --model-path <m1.pkl> --camera 1 --minutes 3
    python -m visual_attention.live.panel --model-path <m1.pkl> --video <kendi kaydınız.mp4>

- Tarayıcıda http://127.0.0.1:8765 açılır. Kamera modunda önce "Kurulum" ekranında konum
  ayarlanır (görüntü yalnız bellekte, diske yazılmaz); "Başlat" ile görüntü kapanır ve
  yalnız yüz noktaları, el iskeleti ve telefon kutusu çizilir.
- Video modu (B planı) yalnız kendi kaydınızla kullanılır; video gerçek zamanlı oynatılır,
  görüntü gösterilmez.
- Varsayılan oturum 90 sn. Oturum bitince paneldeki "Yeni oturum" ile yenisi başlar; komutu
  yeniden yazmak gerekmez. Program Ctrl+C ile kapanır.
- Kararlar mevcut canlı prototipten (`LivePipeline`) gelir; panel karar mantığını değiştirmez.
- Saniye günlüğü ve özet `local_data/live/` altına yazılır (yalnız sayılar).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from visual_attention.live.__main__ import CSV_COLUMNS, csv_row, format_summary, summary_dict
from visual_attention.live.panel.results import find_latest_run, load_results
from visual_attention.live.panel.runner import RecordingExtractor, serve_sessions
from visual_attention.live.panel.server import HOST, start_server
from visual_attention.live.panel.state import PanelState
from visual_attention.live.pipeline import LivePipeline
from visual_attention.methods.model_io import load_model

DEFAULT_LOG_DIR = Path("local_data/live")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model-path", type=Path, required=True, help="save_model ile yazılmış .pkl")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--camera", type=int, default=0, help="OpenCV kamera numarası")
    src.add_argument("--video", type=Path, default=None, help="B planı: kendi kaydınız (.mp4)")
    ap.add_argument(
        "--minutes",
        type=float,
        default=1.5,
        help="Oturum süresi (varsayılan 1,5 = 90 sn; 0 = Durdur'a kadar)",
    )
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--results-dir", type=Path, default=None, help="Varsayılan: en son rapor")
    ap.add_argument("--no-browser", action="store_true", help="Tarayıcıyı kendiliğinden açma")
    ap.add_argument("--phone-every", type=int, default=1)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--models", type=Path, default=Path("models"), help="MediaPipe modelleri")
    ap.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    loaded = load_model(args.model_path)
    model_info = {k: loaded.meta.get(k) for k in ("model_id", "model_version", "purpose")}
    run_dir = args.results_dir or find_latest_run()
    results = load_results(run_dir)

    from visual_attention.capture import FileVideoSource, LiveVideoSource
    from visual_attention.features.extractor import FeatureExtractor

    kind = "video" if args.video else "camera"
    seconds = None if args.minutes <= 0 else args.minutes * 60
    state = PanelState(source_kind=kind, minutes=args.minutes or None, model_info=model_info)
    server = start_server(state, results, args.port)
    url = f"http://{HOST}:{args.port}/"
    print(f"Panel: {url}  (yalnız bu bilgisayarda; kapatmak için Ctrl+C)")
    if not args.no_browser:
        webbrowser.open(url)

    def make_session_id() -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"REPLAY_{stamp}" if args.video else f"LIVE_{stamp}"

    source = (
        FileVideoSource(args.video, "REPLAY")
        if args.video
        else LiveVideoSource(args.camera, "LIVE", width=args.width, height=args.height)
    )
    args.log_dir.mkdir(parents=True, exist_ok=True)
    extractor = RecordingExtractor(FeatureExtractor.from_models(args.models))
    files: dict[str, object] = {}

    def open_frames():
        if args.video:  # her oturumda video baştan oynar
            source.close()
            source.open()
        return source.frames()

    def start_session(session_id: str):
        f = (args.log_dir / f"{session_id}.csv").open("w", encoding="utf-8", newline="")
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        files[session_id] = f
        pipeline = LivePipeline(
            extractor,
            loaded.model,
            session_id,
            phone_every=args.phone_every,
            nominal_fps=source.stats.nominal_fps,
        )

        def on_second(second) -> None:
            writer.writerow(csv_row(second))
            f.flush()

        print(f"Oturum {session_id} hazır (panelde Başlat).")
        return pipeline, on_second

    def end_session(session_id: str, pipeline, interrupted: bool) -> dict:
        files.pop(session_id).close()
        d = summary_dict(pipeline.finish(), interrupted=interrupted, model_meta=loaded.meta)
        summary_path = args.log_dir / f"{session_id}.summary.json"
        summary_path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        print(format_summary(d))
        print(f"Özet: {summary_path}  —  yeni oturum için panelde \"Yeni oturum\".")
        return d

    try:
        with source:
            serve_sessions(
                state,
                extractor=extractor,
                make_session_id=make_session_id,
                open_frames=open_frames,
                start_session=start_session,
                end_session=end_session,
                preview=not args.video,
                max_seconds=seconds,
                pace=bool(args.video),
            )
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        state.error = str(exc)
        print(f"HATA: {exc}")
        return 1
    finally:
        for f in files.values():
            f.close()  # type: ignore[attr-defined]
        extractor.inner.close()
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
