"""M1: Random Forest pencere modeli ve θ ile BELIRSIZ çıktısı (P6-01, #58).

Kaynak: öneri v5 §2.6 (yöntem tablosu, BELİRSİZ kuralı), §2.7 (LOSO, iç GroupKFold);
Breiman (2001).

Öznitelik vektörü: pencerelemenin ürettiği tüm özetler (`windowing.builder`: sayısal
alanların `_mean/_std/_delta`'sı, `_ratio`'lar, `phone_visible_ratio`,
`hand_detected_ratio`), `face_detected_ratio` ve `|head_yaw_deg_mean|`. M0'nun kullandığı
göstergeler bu vektörün içindedir. Eksik değer NaN olarak kalır; scikit-learn Random Forest
eksik değeri doğrudan işler (doldurma yapılmaz, ölçekleme gerekmez).

Kararlar (P6-01, Pınar onayı 2026-12-02):
1. Sınıf ağırlıkları ve sınırlı hiperparametre seçimi: 8 aday
   (`class_weight` × `max_depth` × `min_samples_leaf`), yalnız eğitim kişilerinde iç
   GroupKFold ile; ölçüt kişi başı makro-F1 ortalaması (θ uygulanmadan).
2. θ: seçilen ayarın iç katlama dışı (out-of-fold) olasılıkları üzerinde; pencere kapsamı
   ≥ %85 olan adaylar içinde kapsanan pencerelerde kişi başı makro-F1'i en yüksek
   θ.
   Hiçbir aday %85'e ulaşmazsa en yüksek kapsamı veren (en küçük) θ seçilir.
3. Ayrı yüz kuralı yoktur; yüz oranı öznitelik olarak girer. Yalnız geçersiz (boş) pencere
   BELIRSIZ (INVALID_WINDOW) olur: kanıtı olmayan pencereye sınıf verilmez.

Çıktı: en yüksek sınıf olasılığı < θ ise BELIRSIZ (LOW_CONFIDENCE), değilse o sınıf
(MODEL).
Test kişisi hiçbir aşamada (ayar, θ, son model) görülmez.

Grup çıkarma (P6-04, #61): `drop_features` verilirse o sütunlar matristen çıkarılır; ayar
ve θ seçimi kalan sütunlarla aynı yöntemle yapılır. Boş (varsayılan) olduğunda model ana
analizdekiyle birebir aynıdır.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from visual_attention.core.labels import Label
from visual_attention.core.records import Prediction, WindowRecord
from visual_attention.methods.baselines import (
    REASON_INVALID,
    _mean_person_f1,
    _prediction,
    trainable,
)
from visual_attention.methods.loso import DEFAULT_INNER_SPLITS, inner_group_folds, participant_of
from visual_attention.windowing.builder import BOOLEAN_FIELDS, NUMERIC_FIELDS

M1_MODEL_ID = "M1"
M1_VERSION = "m1-0.1.0"

COVERAGE_MIN = 0.85
"""v5 §2.6: θ iç doğrulamada kapsama ≥ %85 sağlanacak biçimde seçilir."""

N_ESTIMATORS = 200
RANDOM_STATE = 2026

REASON_MODEL = "MODEL"
REASON_LOW_CONFIDENCE = "LOW_CONFIDENCE"

FEATURE_KEYS: tuple[str, ...] = (
    *(f"{n}_{s}" for n in NUMERIC_FIELDS for s in ("mean", "std", "delta")),
    *(f"{n}_ratio" for n in BOOLEAN_FIELDS),
    "phone_visible_ratio",
    "hand_detected_ratio",
)
FEATURE_NAMES: tuple[str, ...] = (*FEATURE_KEYS, "face_detected_ratio", "abs_head_yaw_deg_mean")

_MAT, _TEL, _DIS, _BEL = 0, 1, 2, 3
_CLASSES = (Label.MATERYAL, Label.TELEFON, Label.DIS_YON)
_LABEL_TO_CODE = {lab: i for i, lab in enumerate(_CLASSES)}


@dataclass(frozen=True, slots=True)
class RFParams:
    class_weight: str | None
    max_depth: int | None
    min_samples_leaf: int

    def as_dict(self) -> dict[str, object]:
        return {
            "class_weight": self.class_weight,
            "max_depth": self.max_depth,
            "min_samples_leaf": self.min_samples_leaf,
            "n_estimators": N_ESTIMATORS,
            "max_features": "sqrt",
        }


PARAM_GRID: tuple[RFParams, ...] = tuple(
    RFParams(cw, depth, leaf)
    for cw in (None, "balanced")
    for depth in (None, 12)
    for leaf in (1, 5)
)
"""8 aday: sınıf ağırlığı × derinlik sınırı × yaprak büyüklüğü."""

THETA_CANDIDATES: tuple[float, ...] = tuple(round(0.34 + 0.02 * i, 2) for i in range(31))
"""1/3'ten (üç sınıfta en yüksek olasılığın alt sınırı) 0,94'e kadar."""


def _nan(v: float | None) -> float:
    return np.nan if v is None else float(v)


def feature_matrix(windows: Sequence[WindowRecord]) -> np.ndarray:
    """Pencerelerden sabit sıralı öznitelik matrisi (`FEATURE_NAMES`)."""
    rows = []
    for w in windows:
        agg = w.aggregates
        yaw = _nan(agg.get("head_yaw_deg_mean"))
        rows.append(
            [_nan(agg.get(k)) for k in FEATURE_KEYS] + [_nan(w.face_detected_ratio), abs(yaw)]
        )
    return np.asarray(rows, dtype=float).reshape(len(windows), len(FEATURE_NAMES))


def _forest(p: RFParams) -> RandomForestClassifier:
    return RandomForestClassifier(
        n_estimators=N_ESTIMATORS,
        max_features="sqrt",
        class_weight=p.class_weight,
        max_depth=p.max_depth,
        min_samples_leaf=p.min_samples_leaf,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )


def _proba3(model: RandomForestClassifier, x: np.ndarray) -> np.ndarray:
    """Üç sınıf sütunlu olasılık (eğitimde görülmeyen sınıf sütunu 0)."""
    out = np.zeros((len(x), len(_CLASSES)))
    if len(x):
        out[:, model.classes_.astype(int)] = model.predict_proba(x)
    return out


def _decide(proba: np.ndarray, theta: float) -> np.ndarray:
    codes = proba.argmax(axis=1).astype(np.int8)
    codes[proba.max(axis=1) < theta] = _BEL
    return codes


def select_theta(
    proba: np.ndarray, ref: np.ndarray, person: np.ndarray
) -> tuple[float, float, float | None]:
    """(θ, kapsam, kapsanan pencerelerde kişi başı makro-F1).

    Kapsam ≥ COVERAGE_MIN adaylar içinde F1'i en yüksek θ; eşitlikte daha yüksek kapsam
    (daha küçük θ). Hiçbiri yetmezse en küçük θ.
    """
    best: tuple[float, float, float | None] | None = None
    for theta in THETA_CANDIDATES:
        pred = _decide(proba, theta)
        covered = pred != _BEL
        cov = float(covered.mean()) if len(pred) else 0.0
        if cov < COVERAGE_MIN:
            continue
        f1 = _mean_person_f1(ref[covered], pred[covered], person[covered])
        if best is None or f1 > best[2]:
            best = (theta, cov, f1)
    if best is None:
        theta = THETA_CANDIDATES[0]
        pred = _decide(proba, theta)
        covered = pred != _BEL
        cov = float(covered.mean()) if len(pred) else 0.0
        f1 = (
            _mean_person_f1(ref[covered], pred[covered], person[covered])
            if covered.any()
            else None
        )
        best = (theta, cov, f1)
    return best


class M1RandomForest:
    model_id = M1_MODEL_ID

    def __init__(
        self,
        inner_splits: int = DEFAULT_INNER_SPLITS,
        grid: Sequence[RFParams] = PARAM_GRID,
        drop_features: Iterable[str] = (),
    ) -> None:
        drop = tuple(sorted(set(drop_features)))
        unknown = sorted(set(drop) - set(FEATURE_NAMES))
        if unknown:
            raise ValueError(f"Bilinmeyen öznitelik: {unknown}")
        if len(drop) == len(FEATURE_NAMES):
            raise ValueError("Bütün öznitelikler çıkarılamaz")
        self.inner_splits = inner_splits
        self.grid = tuple(grid)
        self.drop_features = drop
        self.model: RandomForestClassifier | None = None
        self.best: RFParams | None = None
        self.theta: float | None = None
        self.inner_cv_score: float | None = None
        self.inner_coverage: float | None = None
        self.inner_covered_f1: float | None = None
        self.inner_folds = 0
        self.grid_scores: dict[RFParams, float] = {}

    def fit(self, windows: Sequence[WindowRecord]) -> None:
        train = [w for w in trainable(windows) if w.is_valid]
        if not train:
            raise ValueError("M1 için eğitim hedefi olan geçerli pencere yok")
        x = self._select(feature_matrix(train))
        y = np.array([_LABEL_TO_CODE[Label(w.train_label.value)] for w in train], dtype=np.int8)
        groups = [participant_of(w.session_id) for w in train]
        persons = sorted(set(groups))
        person = np.array([persons.index(g) for g in groups])

        folds = (
            [
                (np.asarray(tr), np.asarray(va))
                for tr, va in inner_group_folds(groups, self.inner_splits)
            ]
            if len(persons) >= 2
            else []
        )
        self.inner_folds = len(folds)

        if folds:
            # 1) Ayar seçimi: iç katlama dışı olasılıklar, θ uygulanmadan kişi başı makro-F1
            oof_by_params: dict[RFParams, np.ndarray] = {}
            for p in self.grid:
                oof = np.zeros((len(y), len(_CLASSES)))
                scores = []
                for tr, va in folds:
                    m = _forest(p).fit(x[tr], y[tr])
                    oof[va] = _proba3(m, x[va])
                    pred = oof[va].argmax(axis=1)
                    scores.append(_mean_person_f1(y[va], pred, person[va]))
                self.grid_scores[p] = float(np.mean(scores))
                oof_by_params[p] = oof
            # Eşitlikte ızgara sırası (daha sade ayar önce) korunur
            self.best = max(self.grid, key=lambda p: self.grid_scores[p])
            self.inner_cv_score = self.grid_scores[self.best]
            # 2) θ: seçilen ayarın katlama dışı olasılıkları
            self.theta, self.inner_coverage, self.inner_covered_f1 = select_theta(
                oof_by_params[self.best], y, person
            )
        else:
            # Tek eğitim kişisi: iç doğrulama yok; ilk (en sade) ayar ve en küçük θ
            self.best = self.grid[0]
            self.theta = THETA_CANDIDATES[0]

        # 3) Son model: tüm eğitim kişileri
        self.model = _forest(self.best).fit(x, y)

    def predict_proba(self, windows: Sequence[WindowRecord]) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("Önce fit çağrılmalı")
        return _proba3(self.model, self._select(feature_matrix(windows)))

    @property
    def feature_names(self) -> tuple[str, ...]:
        """Modelin kullandığı sütunlar (çıkarılanlar hariç, `FEATURE_NAMES` sırasıyla)."""
        drop = set(getattr(self, "drop_features", ()))  # eski kayıtlı modellerde alan yok
        return tuple(n for n in FEATURE_NAMES if n not in drop)

    def _select(self, x: np.ndarray) -> np.ndarray:
        if not getattr(self, "drop_features", ()):
            return x
        keep = [i for i, n in enumerate(FEATURE_NAMES) if n not in set(self.drop_features)]
        return x[:, keep]

    def predict(self, windows: Sequence[WindowRecord]) -> list[Prediction]:
        if self.model is None or self.theta is None:
            raise RuntimeError("Önce fit çağrılmalı")
        proba = self.predict_proba(windows)
        out = []
        for w, pr in zip(windows, proba, strict=True):
            if not w.is_valid:
                out.append(_prediction(w, self.model_id, Label.BELIRSIZ, REASON_INVALID))
            elif pr.max() < self.theta:
                out.append(_prediction(w, self.model_id, Label.BELIRSIZ, REASON_LOW_CONFIDENCE))
            else:
                label = _CLASSES[int(pr.argmax())]
                out.append(_prediction(w, self.model_id, label, REASON_MODEL))
        return out

    @property
    def params(self) -> dict[str, object]:
        drop = getattr(self, "drop_features", ())
        return {
            "version": M1_VERSION,
            **({} if self.best is None else self.best.as_dict()),
            "theta": self.theta,
            "coverage_min": COVERAGE_MIN,
            "inner_cv_macro_f1": self.inner_cv_score,
            "inner_coverage": self.inner_coverage,
            "inner_covered_macro_f1": self.inner_covered_f1,
            "inner_folds": self.inner_folds,
            "n_features": len(self.feature_names),
            # Yalnız grup çıkarmada yazılır; ana analizin fold_params.json'u değişmez
            **({"drop_features": list(drop)} if drop else {}),
        }

    def feature_importances(self) -> dict[str, float]:
        """Son modelin Gini önemleri (P6-04 grup çıkarma analizine yardımcı, sonuç değildir)."""
        if self.model is None:
            raise RuntimeError("Önce fit çağrılmalı")
        return dict(
            zip(self.feature_names, self.model.feature_importances_.tolist(), strict=True)
        )
