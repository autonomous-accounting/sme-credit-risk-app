"""Load portable model bundles; predict calibrated PD and exact per-feature contributions."""
import json
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


@dataclass
class Bundle:
    name: str
    meta: dict
    estimator: object
    spec: dict
    metrics: dict
    card: str
    dir: Path
    categorical: list = field(default_factory=list)

    @property
    def cols(self):
        return self.meta["cols"]

    @property
    def version(self):
        return self.meta["version"]

    # ------------------------------------------------------------------ inputs
    def _native(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X[self.cols].copy()
        for c, cats in self.meta.get("categories", {}).items():
            X[c] = pd.Categorical(X[c].astype(str), categories=cats)
        return X

    def _encoded(self, X: pd.DataFrame):
        return self.estimator.named_steps["prep"].transform(X[self.cols])

    # ------------------------------------------------------------------ outputs
    def raw_logit(self, X: pd.DataFrame) -> np.ndarray:
        if self.meta["encoding"] == "pipeline":
            p = self.estimator.predict_proba(X[self.cols])[:, 1]
        else:
            p = self.estimator.predict_proba(self._native(X))[:, 1]
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p))

    def predict_pd(self, X: pd.DataFrame) -> np.ndarray:
        c = self.meta["calibration"]
        z = c["slope"] * self.raw_logit(X) + c["intercept"]
        return 1 / (1 + np.exp(-z))

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        return self.explain(X)[0]

    def explain(self, X: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
        """Exact TreeSHAP contributions per input column and the base value, both in calibrated log-odds.

        The Platt calibrator is affine in log-odds, so scaling raw contributions by its slope keeps them exact:
        calibrated logit = sum(contributions) + base.
        """
        c = self.meta["calibration"]
        if self.meta["encoding"] == "pipeline":
            import xgboost as xgb
            Z = self._encoded(X)
            names = list(self.estimator.named_steps["prep"].get_feature_names_out())
            raw = self.estimator.named_steps["clf"].get_booster().predict(xgb.DMatrix(Z), pred_contribs=True)
            df = pd.DataFrame(raw[:, :-1] * c["slope"], columns=names)
            source = {n: _source_column(n, self.cols) for n in names}
            df = df.T.groupby(source).sum().T[self.cols]
        else:
            raw = self.estimator.predict(self._native(X), pred_contrib=True)
            df = pd.DataFrame(raw[:, :-1] * c["slope"], columns=self.cols)
        base = raw[:, -1] * c["slope"] + c["intercept"]
        return df, base

    def tier(self, p: float) -> str:
        bins, labels = self.meta["risk_tier_bins"], self.meta["risk_tier_labels"]
        for lo, hi, lab in zip(bins[:-1], bins[1:], labels):
            if lo <= p < hi:
                return lab
        return labels[-1]


def _source_column(encoded_name: str, cols: list[str]) -> str:
    if encoded_name.startswith("missingindicator_"):
        return encoded_name[len("missingindicator_"):]
    if encoded_name in cols:
        return encoded_name
    # one-hot columns are "<feature>_<level>"; pick the longest matching feature name
    matches = [c for c in cols if encoded_name.startswith(c + "_")]
    return max(matches, key=len) if matches else encoded_name


def load_bundle(directory: Path) -> Bundle:
    meta = json.loads((directory / "meta.json").read_text())
    return Bundle(name=meta["name"], meta=meta, estimator=joblib.load(directory / "estimator.joblib"),
                  spec=json.loads((directory / "feature_spec.json").read_text()),
                  metrics=json.loads((directory / "metrics.json").read_text()),
                  card=(directory / "MODEL_CARD.md").read_text(encoding="utf-8"), dir=directory,
                  categorical=meta.get("categorical", []))
