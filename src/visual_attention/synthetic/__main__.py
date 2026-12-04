"""Komut satırı: verisiz uçtan uca doğrulama için sentetik demo veri seti yazar (P6-08, #64).

SENTETİKTİR, GERÇEK VERİ DEĞİLDİR. Gerçek kayıt ve etiket olmadan, temiz bir klonda
deney çalıştırıcısının (#59) uçtan uca çalıştığını göstermek içindir. Bu veriden hiçbir sonuç,
eşik veya model türetilmez ve raporlanmaz.

Çıktı yalnız `local_data/synthetic_demo/` altına yazılır (Git'e girmez), gerçek verinin
klasörlerinden (`derived_features/`, `labels/`) ayrıdır. Katılımcı kodları P9 ile başlar
(P901, P902, ...), öznitelik sürümü `syn-*`, etiketleyici A1'dir; gerçek gönüllü
kodlarıyla karışmaz.

Örnek:
    python -m visual_attention.synthetic
    python -m visual_attention.experiments.run \\
        --features local_data/synthetic_demo/features \\
        --labels local_data/synthetic_demo/labels \\
        --results local_data/synthetic_demo/results
"""

from __future__ import annotations

import argparse
from pathlib import Path

from visual_attention.core.status import LabelRound
from visual_attention.labeling.elan import SessionType
from visual_attention.storage import FeatureStore
from visual_attention.synthetic.labels import elan_filename, write_elan_tsv
from visual_attention.synthetic.session import (
    SOURCE_MODE,
    SYNTHETIC_BASE_SEED,
    SyntheticConfig,
    generate_synthetic_session,
    synthetic_participants,
)

DEFAULT_OUT = Path("local_data/synthetic_demo")


def write_demo_dataset(
    out: str | Path = DEFAULT_OUT,
    n_participants: int = 4,
    *,
    base_seed: int = SYNTHETIC_BASE_SEED,
    session_types: tuple[SessionType, ...] = (SessionType.SCENARIO, SessionType.FREE),
    config: SyntheticConfig | None = None,
    overwrite: bool = False,
) -> list[str]:
    """Sentetik oturumları `<out>/features` ve `<out>/labels` altına yazar.

    Yazılan oturum kodlarını döndürür.

    `out` doluysa `overwrite=True` olmadan yazmaz. Öznitelik deposu gereği `out` bir
    `local_data/` klasörünün altında olmalıdır.
    """
    out = Path(out)
    if n_participants < 2:
        raise ValueError("LOSO için en az 2 sentetik katılımcı gerekir")
    if out.exists() and any(out.iterdir()) and not overwrite:
        raise FileExistsError(f"Klasör boş değil (--overwrite ile yazılır): {out}")
    store = FeatureStore(out / "features")
    labels_dir = out / "labels"
    labels_dir.mkdir(parents=True, exist_ok=True)

    sessions: list[str] = []
    for pid in synthetic_participants(n_participants):
        for stype in session_types:
            s = generate_synthetic_session(pid, stype, base_seed, config)
            store.write(
                s.features,
                meta={
                    "source_mode": SOURCE_MODE,
                    "nominal_fps": s.fps,
                    "base_seed": base_seed,
                    "duration_ms": s.duration_ms,
                },
                overwrite=overwrite,
            )
            name = elan_filename(s.session_id, LabelRound.R1, "A1")
            write_elan_tsv(s.label_intervals, labels_dir / name)
            sessions.append(s.session_id)
    return sessions


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--participants", type=int, default=4, help="Sentetik katılımcı sayısı")
    ap.add_argument("--seed", type=int, default=SYNTHETIC_BASE_SEED, help="Ana tohum")
    ap.add_argument(
        "--scenario-only", action="store_true", help="Yalnız senaryolu oturumlar (daha hızlı)"
    )
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    types = (
        (SessionType.SCENARIO,) if args.scenario_only else (SessionType.SCENARIO, SessionType.FREE)
    )
    sessions = write_demo_dataset(
        args.out,
        args.participants,
        base_seed=args.seed,
        session_types=types,
        overwrite=args.overwrite,
    )
    print(f"SENTETİK demo veri seti ({len(sessions)} oturum, sonuç değildir): {args.out}")
    print(f"  öznitelikler: {args.out / 'features'}")
    print(f"  etiketler:    {args.out / 'labels'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
