"""Validación del estimador propio contra referencias independientes.

1. Punto y EE de razones vs. la librería `svy` (Taylor, diseño estratificado
   por conglomerados con reemplazo) — deben coincidir numéricamente.
2. Cobertura empírica del IC 95% de la brecha F−M por simulación (el EE de la
   brecha captura la covarianza por UPM compartidas).
3. Casos unitarios de cuantiles ponderados y mediana de Woodruff.
"""

import numpy as np
import pandas as pd
import polars as pl
import pytest
import svy

from enoe.indicators.estimator import (
    make_roster,
    median_woodruff,
    ratio_estimate,
    ratio_gap,
    weighted_quantile,
)


def _sim(seed: int, n_strata: int = 10, psus: int = 4, m: int = 5):
    rng = np.random.default_rng(seed)
    n = n_strata * psus * m
    strata = np.repeat(np.arange(n_strata), psus * m)
    psu = strata * 100 + np.tile(np.repeat(np.arange(psus), m), n_strata)
    cluster_effect = rng.normal(0, 1, n_strata * psus)[strata * psus + (psu % 100)]
    w = rng.uniform(50, 150, n)
    y = 10 + 0.3 * strata + cluster_effect + rng.normal(0, 3, n)
    return pd.DataFrame({"strata": strata.astype(str), "psu": psu.astype(str), "w": w, "y": y})


def test_ratio_matches_svy():
    df = _sim(7)
    x = np.ones(len(df))
    roster = make_roster(df["strata"], df["psu"])
    r_own, se_own = ratio_estimate(df["w"].values, df["y"].values, x, df["strata"], df["psu"], roster)

    s = svy.Sample(
        pl.DataFrame(df.assign(x=x)),
        svy.Design(stratum="strata", psu="psu", wgt="w", wr=True),
    )
    ref = svy.Estimation(s).ratio("y", "x")
    assert r_own == pytest.approx(float(ref.to_polars()["est"][0]), rel=1e-10)
    assert se_own == pytest.approx(float(ref.to_polars()["se"][0]), rel=1e-6)


def test_proportion_domain_matches_svy():
    """Estimación de dominio (y=0 fuera del dominio) contra svy sobre el subconjunto
    con el universo completo de UPM — equivalente al enfoque de dominio clásico."""
    df = _sim(11)
    rng = np.random.default_rng(3)
    dom = rng.uniform(size=len(df)) < 0.6
    bin_y = (df["y"] > 10).astype(float).values
    roster = make_roster(df["strata"], df["psu"])
    p_own, se_own = ratio_estimate(
        df["w"].values, np.where(dom, bin_y, 0.0), dom.astype(float), df["strata"], df["psu"], roster
    )
    s = svy.Sample(
        pl.DataFrame(df.assign(yd=np.where(dom, bin_y, 0.0), xd=dom.astype(float))),
        svy.Design(stratum="strata", psu="psu", wgt="w", wr=True),
    )
    ref = svy.Estimation(s).ratio("yd", "xd")
    assert p_own == pytest.approx(float(ref.to_polars()["est"][0]), rel=1e-10)
    assert se_own == pytest.approx(float(ref.to_polars()["se"][0]), rel=1e-6)


def test_gap_ci_coverage():
    """El IC 95% de la brecha debe cubrir la brecha verdadera ~95% de las veces."""
    true_gap = -2.0
    hits = 0
    reps = 300
    for seed in range(reps):
        rng = np.random.default_rng(seed)
        df = _sim(seed, n_strata=8, psus=5, m=6)
        sexo_f = rng.uniform(size=len(df)) < 0.5
        df.loc[sexo_f, "y"] += true_gap
        w, y = df["w"].values, df["y"].values
        roster = make_roster(df["strata"], df["psu"])
        gap, se = ratio_gap(
            w,
            np.where(sexo_f, y, 0.0), sexo_f.astype(float),
            np.where(~sexo_f, y, 0.0), (~sexo_f).astype(float),
            df["strata"], df["psu"], roster,
        )
        if abs(gap - true_gap) <= 1.96 * se:
            hits += 1
    coverage = hits / reps
    assert 0.90 <= coverage <= 0.985, f"cobertura {coverage:.3f} fuera de rango"


def test_weighted_quantile_basic():
    v = np.array([1.0, 2.0, 3.0, 4.0])
    w = np.array([1.0, 1.0, 1.0, 1.0])
    assert weighted_quantile(v, w, 0.5) == 2.0
    w2 = np.array([1.0, 1.0, 10.0, 1.0])
    assert weighted_quantile(v, w2, 0.5) == 3.0


def test_median_woodruff_reasonable():
    df = _sim(21, n_strata=12, psus=6, m=8)
    vals = np.exp(df["y"].values / 5)
    mask = np.ones(len(df), dtype=bool)
    roster = make_roster(df["strata"], df["psu"])
    med, lo, hi, se = median_woodruff(vals, df["w"].values, df["strata"], df["psu"], roster, mask)
    assert lo < med < hi
    assert med == pytest.approx(weighted_quantile(vals, df["w"].values, 0.5))
    # comparación laxa con la mediana de svy (métodos de IC distintos)
    s = svy.Sample(
        pl.DataFrame({"strata": df["strata"], "psu": df["psu"], "w": df["w"], "v": vals}),
        svy.Design(stratum="strata", psu="psu", wgt="w", wr=True),
    )
    ref = svy.Estimation(s).median("v")
    assert med == pytest.approx(float(ref.to_polars()["est"][0]), rel=0.02)


def test_singleton_stratum_no_crash():
    df = _sim(5)
    extra = df.iloc[:3].copy()
    extra["strata"], extra["psu"] = "99", "9901"
    df2 = pd.concat([df, extra], ignore_index=True)
    roster = make_roster(df2["strata"], df2["psu"])
    x = np.ones(len(df2))
    r, se = ratio_estimate(df2["w"].values, df2["y"].values, x, df2["strata"], df2["psu"], roster)
    assert np.isfinite(r) and np.isfinite(se) and se > 0
