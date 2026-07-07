"""Estimación con diseño muestral complejo: linealización de Taylor.

Diseño ENOE: estratificado (est_d) con conglomerados (upm) como unidad primaria,
ponderado por el factor de expansión (fac). Se usa la aproximación estándar de
"conglomerados últimos con reemplazo" (equivalente a `svyset upm [pw=fac],
strata(est_d)` en Stata o `svydesign(ids=~upm, strata=~est_d, weights=~fac,
nest=TRUE)` en R): la varianza se estima con los totales por UPM dentro de cada
estrato. Verificado empíricamente: los códigos de upm se repiten entre estratos
en vintages viejos, por lo que la UPM SIEMPRE se identifica como (est_d, upm).

Estratos con una sola UPM (8–16 por trimestre): se usa el ajuste tipo
`survey.lonely.psu="adjust"` — el estrato singleton contribuye su desviación
respecto a la media global de totales por UPM.

Medianas: intervalo de Woodruff (1952) — se invierte el IC de la función de
distribución estimada en la mediana, como svyquantile (R) / epctile (Stata).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

Z95 = 1.959963984540054


def _psu_totals(u: np.ndarray, strata: pd.Series, psu: pd.Series, roster: pd.DataFrame) -> pd.DataFrame:
    """Totales de u por (estrato, UPM), incluyendo con 0 las UPM sin observaciones
    en el dominio (una UPM del estrato sin casos del dominio sigue contando)."""
    d = pd.DataFrame({"s": strata.values, "p": psu.values, "u": u})
    tot = d.groupby(["s", "p"], sort=False, observed=True)["u"].sum()
    out = roster.merge(tot.rename("u"), left_on=["s", "p"], right_index=True, how="left")
    out["u"] = out["u"].fillna(0.0)
    return out


def taylor_variance(u: np.ndarray, strata: pd.Series, psu: pd.Series, roster: pd.DataFrame) -> float:
    """Varianza del total estimado Σu con u = w·z (residuos linealizados ponderados)."""
    t = _psu_totals(u, strata, psu, roster)
    grand_mean = t["u"].mean()
    var = 0.0
    for _, g in t.groupby("s", sort=False, observed=True):
        n_h = len(g)
        if n_h == 1:
            var += (g["u"].iloc[0] - grand_mean) ** 2  # ajuste para estrato singleton
        else:
            zbar = g["u"].mean()
            var += n_h / (n_h - 1) * ((g["u"] - zbar) ** 2).sum()
    return var


def make_roster(strata: pd.Series, psu: pd.Series) -> pd.DataFrame:
    return (
        pd.DataFrame({"s": strata.values, "p": psu.values})
        .drop_duplicates()
        .reset_index(drop=True)
    )


def ratio_estimate(
    w: np.ndarray,
    y: np.ndarray,
    x: np.ndarray,
    strata: pd.Series,
    psu: pd.Series,
    roster: pd.DataFrame,
) -> tuple[float, float]:
    """Razón R = Σwy/Σwx con EE por linealización. Devuelve (R, se)."""
    X = float(np.sum(w * x))
    if X <= 0:
        return np.nan, np.nan
    R = float(np.sum(w * y)) / X
    u = w * (y - R * x) / X
    return R, float(np.sqrt(taylor_variance(u, strata, psu, roster)))


def ratio_gap(
    w: np.ndarray,
    y_f: np.ndarray,
    x_f: np.ndarray,
    y_m: np.ndarray,
    x_m: np.ndarray,
    strata: pd.Series,
    psu: pd.Series,
    roster: pd.DataFrame,
) -> tuple[float, float]:
    """Brecha R_F − R_M con EE que captura la covarianza (mismas UPM en ambos dominios)."""
    X_f, X_m = float(np.sum(w * x_f)), float(np.sum(w * x_m))
    if X_f <= 0 or X_m <= 0:
        return np.nan, np.nan
    R_f = float(np.sum(w * y_f)) / X_f
    R_m = float(np.sum(w * y_m)) / X_m
    u = w * ((y_f - R_f * x_f) / X_f - (y_m - R_m * x_m) / X_m)
    return R_f - R_m, float(np.sqrt(taylor_variance(u, strata, psu, roster)))


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Cuantil ponderado (definición de función de distribución escalonada)."""
    if len(values) == 0:
        return np.nan
    order = np.argsort(values, kind="mergesort")
    v, wt = values[order], weights[order]
    cum = np.cumsum(wt)
    target = q * cum[-1]
    idx = int(np.searchsorted(cum, target, side="left"))
    return float(v[min(idx, len(v) - 1)])


def median_woodruff(
    values: np.ndarray,
    w: np.ndarray,
    strata: pd.Series,
    psu: pd.Series,
    roster: pd.DataFrame,
    mask: np.ndarray,
) -> tuple[float, float, float, float]:
    """Mediana ponderada del dominio `mask` con IC de Woodruff.

    Devuelve (mediana, ci_low, ci_high, se_aprox). Las observaciones fuera del
    dominio entran con 0 en la linealización (estimación de dominio correcta).
    """
    vals_d, w_d = values[mask], w[mask]
    if vals_d.size == 0 or np.sum(w_d) <= 0:
        return np.nan, np.nan, np.nan, np.nan
    med = weighted_quantile(vals_d, w_d, 0.5)
    # p = proporción (dominio) con valor ≤ mediana; EE de p por linealización
    y = np.where(mask, (values <= med).astype(float), 0.0)
    x = mask.astype(float)
    p, se_p = ratio_estimate(w, y, x, strata, psu, roster)
    lo_p, hi_p = max(0.0, p - Z95 * se_p), min(1.0, p + Z95 * se_p)
    lo, hi = weighted_quantile(vals_d, w_d, lo_p), weighted_quantile(vals_d, w_d, hi_p)
    return med, lo, hi, (hi - lo) / (2 * Z95)
