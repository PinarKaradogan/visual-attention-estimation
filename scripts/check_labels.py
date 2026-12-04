"""ELAN etiket dosyalarını yerelde kontrol eder ve yalnız özet tablo yazdırır.

Etiket dosyaları hiçbir yere gönderilmez; çıktıda yalnız P kodu, süreler ve sayılar var.

Kullanım (proje klasöründe, .venv etkin):
    python scripts\\check_labels.py
    python scripts\\check_labels.py --labels local_data\\labels --videos D:\\VAE-recordings

Denetimler (her .txt için):
- Dosya adı protokole uygun mu (Pxx_SCENARIO|FREE_r1|r2|final_Ax.txt)
- Her satır 3 sütun mu, milisaniyeler tam sayı mı, etiket sözlükte mi
- Başlangıç 0'da mı, aralıklar arasında BOŞLUK veya ÇAKIŞMA var mı
- Arka arkaya aynı etiket (birleştirilmesi gereken bölünmüş aralık) var mı
- 0,5 sn'den kısa aralık (uyarı)
- Son etiketin bitişi beklenen oturum süresine (SCENARIO 20 dk, FREE 10 dk) yakın mı;
  --videos verilirse gerçek video süresiyle karşılaştırılır
- Sınıf süreleri, BELIRSIZ yüzdesi ve >= 3 sn TELEFON / DIS_YON olay sayıları
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

VOCAB = ("MATERYAL", "TELEFON", "DIS_YON", "BELIRSIZ")
EVENT_CLASSES = ("TELEFON", "DIS_YON")
EVENT_MIN_MS = 3000  # kesinti tanımı: >= 3 sn
SHORT_MS = 500
GAP_TOLERANCE_MS = 0  # boşluk kuralı: hiç boşluk yok
START_TOLERANCE_MS = 100  # ELAN ilk kareyi (~33 ms) başlangıç alabilir
END_TOLERANCE_MS = 2000  # son etiket video sonuna en fazla 2 sn uzak olabilir
EXPECTED_MS = {"SCENARIO": 20 * 60 * 1000, "FREE": 10 * 60 * 1000}
EXPECTED_EVENTS_SCENARIO = 6  # senaryoda sınıf başına planlanan olay

FILENAME = re.compile(
    r"^(?P<participant>P\d{2,})_(?P<session>SCENARIO|FREE)_"
    r"(?P<round>r1|r2|final)_(?P<annotator>A\d+)\.txt$"
)


@dataclass
class Report:
    name: str
    session: str = "?"
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    end_ms: int = 0
    durations: dict[str, int] = field(default_factory=lambda: {c: 0 for c in VOCAB})
    events: dict[str, int] = field(default_factory=lambda: {c: 0 for c in EVENT_CLASSES})

    @property
    def ok(self) -> bool:
        return not self.errors


def fmt(ms: int) -> str:
    s = ms / 1000
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


def read_rows(path: Path, rep: Report) -> list[tuple[int, int, str]]:
    rows: list[tuple[int, int, str]] = []
    text = path.read_text(encoding="utf-8-sig")
    for n, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        cols = [c.strip() for c in raw.split("\t")]
        while cols and cols[-1] == "":  # ELAN bazen sona fazladan sekme koyar
            cols.pop()
        if n == 1 and cols[:3] == ["start_ms", "end_ms", "label"]:
            continue
        if len(cols) != 3:
            rep.errors.append(f"{n}. satır 3 sütun değil: {cols}")
            continue
        try:
            start, end = int(cols[0]), int(cols[1])
        except ValueError:
            rep.errors.append(f"{n}. satırda süre msec tam sayı değil: {cols[:2]}")
            continue
        label = cols[2]
        if label not in VOCAB:
            rep.errors.append(f"{n}. satırda sözlük dışı etiket: {label!r}")
            continue
        if end <= start:
            rep.errors.append(f"{n}. satırda bitiş başlangıçtan büyük değil: {start}-{end}")
            continue
        rows.append((start, end, label))
    rows.sort()
    return rows


def video_duration_ms(videos: Path, session_id: str) -> int | None:
    path = videos / f"{session_id}.mp4"
    if not path.exists():
        return None
    try:
        import cv2  # projede zaten kurulu (opencv)
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    finally:
        cap.release()
    if not fps or not frames:
        return None
    return int(frames / fps * 1000)


def check_file(path: Path, videos: Path | None) -> Report:
    rep = Report(name=path.name)
    m = FILENAME.match(path.name)
    if m is None:
        rep.errors.append("Dosya adı protokole uymuyor (ör. P03_SCENARIO_r1_A2.txt)")
        return rep
    rep.session = m["session"]
    rows = read_rows(path, rep)
    if not rows:
        rep.errors.append("Geçerli etiket satırı yok")
        return rep

    if rows[0][0] > START_TOLERANCE_MS:
        rep.errors.append(f"İlk etiket 0'da başlamıyor: {rows[0][0]} ms")
    for (s1, e1, l1), (s2, _e2, l2) in zip(rows, rows[1:], strict=False):
        if s2 < e1:
            rep.errors.append(f"ÇAKIŞMA {fmt(s2)}: {l1} [{fmt(s1)}-{fmt(e1)}] ile {l2}")
        elif s2 - e1 > GAP_TOLERANCE_MS:
            rep.errors.append(f"BOŞLUK {fmt(e1)}-{fmt(s2)} ({s2 - e1} ms)")
        elif l1 == l2:
            rep.warnings.append(f"Arka arkaya aynı etiket {l1} @ {fmt(s2)} (birleştirilebilir)")
    for s, e, lab in rows:
        rep.durations[lab] += e - s
        if e - s < SHORT_MS:
            rep.warnings.append(f"{e - s} ms kısa aralık: {lab} @ {fmt(s)}")
    rep.end_ms = max(e for _, e, _ in rows)

    # olaylar: bitişik aynı sınıf aralıkları birleştirilip >= 3 sn olanlar sayılır
    merged: list[list] = []
    for s, e, lab in rows:
        if merged and merged[-1][2] == lab and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e, lab])
    for s, e, lab in merged:
        if lab in EVENT_CLASSES and e - s >= EVENT_MIN_MS:
            rep.events[lab] += 1
        elif lab in EVENT_CLASSES:
            rep.warnings.append(f"{lab} @ {fmt(s)} {e - s} ms (< 3 sn, olay sayılmaz)")

    session_id = f"{m['participant']}_{m['session']}"
    video_ms = video_duration_ms(videos, session_id) if videos else None
    target = video_ms if video_ms is not None else EXPECTED_MS[rep.session]
    source = "video" if video_ms is not None else "beklenen"
    if abs(rep.end_ms - target) > END_TOLERANCE_MS:
        msg = f"Son etiket {fmt(rep.end_ms)}, {source} süre {fmt(target)}"
        if video_ms is not None and rep.end_ms < target - END_TOLERANCE_MS:
            rep.errors.append(msg + " → video sonuna kadar etiketlenmemiş")
        else:
            rep.warnings.append(msg)
    if rep.session == "SCENARIO":
        for c in EVENT_CLASSES:
            if rep.events[c] != EXPECTED_EVENTS_SCENARIO:
                rep.warnings.append(
                    f"{c} olay sayısı {rep.events[c]} (senaryoda {EXPECTED_EVENTS_SCENARIO})"
                )
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, default=Path("local_data/labels"))
    ap.add_argument("--videos", type=Path, default=None, help="ör. D:\\VAE-recordings")
    ap.add_argument("--pattern", default="P*_r1_*.txt")
    ap.add_argument("--include-pilot", action="store_true", help="P00 pilotunu da kontrol et")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows cmd Türkçe karakter

    files = sorted(args.labels.glob(args.pattern))
    if not args.include_pilot:
        files = [f for f in files if not f.name.startswith("P00_")]  # pilot veri setine girmez
    if not files:
        print(f"Dosya bulunamadı: {args.labels / args.pattern}")
        return 1
    reports = [check_file(f, args.videos) for f in files]

    head = (
        f"{'Dosya':<26}{'Durum':<7}{'Bitiş':>8}"
        f"{'MAT%':>6}{'TEL%':>6}{'DIS%':>6}{'BEL%':>6}{'TEL#':>5}{'DIS#':>5}"
    )
    print(head)
    print("-" * len(head))
    tot_ms = tot_tel = tot_dis = 0
    for r in reports:
        total = sum(r.durations.values()) or 1
        pct = {c: 100 * r.durations[c] / total for c in VOCAB}
        print(
            f"{r.name[:-4]:<26}{'OK' if r.ok else 'HATA':<7}{fmt(r.end_ms):>8}"
            f"{pct['MATERYAL']:6.1f}{pct['TELEFON']:6.1f}"
            f"{pct['DIS_YON']:6.1f}{pct['BELIRSIZ']:6.1f}"
            f"{r.events['TELEFON']:5d}{r.events['DIS_YON']:5d}"
        )
        tot_ms += r.end_ms
        tot_tel += r.events["TELEFON"]
        tot_dis += r.events["DIS_YON"]
    print("-" * len(head))
    print(
        f"Toplam: {len(reports)} dosya, {tot_ms / 60000:.1f} dk, "
        f"TELEFON olayı {tot_tel}, DIS_YON olayı {tot_dis} (H1 hedefi: >= 240 dk, >= 40 / >= 40)"
    )
    for r in reports:
        if r.errors or r.warnings:
            print(f"\n{r.name}")
            for e in r.errors:
                print(f"  HATA  {e}")
            for w in r.warnings[:15]:
                print(f"  uyarı {w}")
            if len(r.warnings) > 15:
                print(f"  ... {len(r.warnings) - 15} uyarı daha")
    return 0 if all(r.ok for r in reports) else 2


if __name__ == "__main__":
    sys.exit(main())
