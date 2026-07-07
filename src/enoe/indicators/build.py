"""Capa de indicadores: panel armonizado → indicadores por trimestre × entidad × sexo.

Para cada indicador se publica: mujeres, hombres, total y la brecha F−M
(mujeres − hombres) con IC 95%. Geografía: nacional (ent=0) y las 32 entidades.

Definiciones (pendientes de visto bueno de Adriana; defaults documentados en
reports/metodologia.md):
- participacion:        PEA / población 15+                       (clase1==1)
- desocupacion:         desocupados / PEA                          (clase2==2)
- informalidad_til1:    ocupación informal / ocupados              (emp_ppal==1)
- sector_informal_tosi1: ocupados en sector informal / ocupados    (tue_ppal==1)
- subocupacion:         subocupados / ocupados                     (sub_o==1)
- quehaceres_dom:       PNEA dedicada a quehaceres domésticos / población 15+
                        (c_inac5c==2; proxy de carga de cuidados — la ENOE no
                        tiene módulo de cuidados, eso es ENUT)
- sin_ingreso_reportado: ocupados con ingocup==0 / ocupados (acompañante de la
                        mediana: no-respuesta + sin ingresos)
- ing_hora_real_mediana: mediana del ingreso real por hora (ing_x_hrs deflactado,
                        base = base_quarter del INPC) entre ocupados con
                        ing_x_hrs>0; IC de Woodruff. La brecha se reporta en %
                        del valor de los hombres ((F−M)/M·100) con EE por
                        aproximación de independencia (documentado).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import polars as pl

from enoe import PROCESSED_DIR
from enoe.indicators.estimator import (
    Z95,
    make_roster,
    median_woodruff,
    ratio_estimate,
    ratio_gap,
)

PANEL = PROCESSED_DIR / "sdem_harmonized.parquet"
INPC = PROCESSED_DIR / "inpc.csv"
OUT = PROCESSED_DIR / "indicadores_enoe.csv"

# (clave, numerador como expresión sobre el DataFrame, denominador)
RATE_DEFS = [
    ("participacion", lambda d: (d["clase1"] == 1), lambda d: np.ones(len(d), dtype=bool)),
    ("desocupacion", lambda d: (d["clase2"] == 2), lambda d: (d["clase1"] == 1)),
    ("informalidad_til1", lambda d: (d["emp_ppal"] == 1), lambda d: (d["clase2"] == 1)),
    ("sector_informal_tosi1", lambda d: (d["tue_ppal"] == 1), lambda d: (d["clase2"] == 1)),
    ("subocupacion", lambda d: (d["sub_o"] == 1), lambda d: (d["clase2"] == 1)),
    ("quehaceres_dom", lambda d: (d["c_inac5c"] == 2), lambda d: np.ones(len(d), dtype=bool)),
    (
        "sin_ingreso_reportado",
        lambda d: (d["clase2"] == 1) & (d["ingocup"] == 0),
        lambda d: (d["clase2"] == 1),
    ),
]


def _rows_for_rate(d, w, strata, psu, roster, key, num, den, base):
    rows = []
    female, male = d["sex"].values == 2, d["sex"].values == 1
    y, x = num(d).values if hasattr(num(d), "values") else num(d), den(d)
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float) if not isinstance(x, np.ndarray) else x.astype(float)
    for sexo, mask in (("total", np.ones(len(d), dtype=bool)), ("mujeres", female), ("hombres", male)):
        est, se = ratio_estimate(w, np.where(mask, y, 0.0), np.where(mask, x, 0.0), strata, psu, roster)
        rows.append(
            base | {
                "indicador": key, "sexo": sexo, "est": est, "se": se,
                "ci_low": est - Z95 * se, "ci_high": est + Z95 * se,
                "n": int(np.sum((x > 0) & mask)),
            }
        )
    gap, se_g = ratio_gap(
        w, np.where(female, y, 0.0), np.where(female, x, 0.0),
        np.where(male, y, 0.0), np.where(male, x, 0.0), strata, psu, roster,
    )
    rows.append(
        base | {
            "indicador": key, "sexo": "brecha_fm", "est": gap, "se": se_g,
            "ci_low": gap - Z95 * se_g, "ci_high": gap + Z95 * se_g,
            "n": int(np.sum(x > 0)),
        }
    )
    return rows


def _rows_for_median(d, w, strata, psu, roster, deflator, base):
    rows = []
    vals = d["ing_x_hrs"].values * deflator
    ocupado_con_ing = (d["clase2"].values == 1) & (d["ing_x_hrs"].values > 0)
    female, male = d["sex"].values == 2, d["sex"].values == 1
    results = {}
    for sexo, mask in (
        ("total", ocupado_con_ing),
        ("mujeres", ocupado_con_ing & female),
        ("hombres", ocupado_con_ing & male),
    ):
        med, lo, hi, se = median_woodruff(vals, w, strata, psu, roster, mask)
        results[sexo] = (med, se)
        rows.append(
            base | {
                "indicador": "ing_hora_real_mediana", "sexo": sexo, "est": med, "se": se,
                "ci_low": lo, "ci_high": hi, "n": int(mask.sum()),
            }
        )
    # brecha relativa (F−M)/M en %, EE por propagación con aproximación de independencia
    (mf, sf), (mm, sm) = results["mujeres"], results["hombres"]
    if np.isfinite(mf) and np.isfinite(mm) and mm > 0:
        gap = (mf - mm) / mm * 100
        se_g = 100 / mm * np.sqrt(sf**2 + (mf / mm) ** 2 * sm**2)
    else:
        gap, se_g = np.nan, np.nan
    rows.append(
        base | {
            "indicador": "brecha_ing_hora_pct", "sexo": "brecha_fm", "est": gap, "se": se_g,
            "ci_low": gap - Z95 * se_g, "ci_high": gap + Z95 * se_g,
            "n": int(ocupado_con_ing.sum()),
        }
    )
    return rows


def estimate_block(d: pd.DataFrame, deflator: float, base: dict) -> list[dict]:
    """Todos los indicadores para un bloque (trimestre × geografía)."""
    w = d["fac"].values.astype(float)
    strata, psu = d["est_d"], d["upm"]
    roster = make_roster(strata, psu)
    rows = []
    for key, num, den in RATE_DEFS:
        rows.extend(_rows_for_rate(d, w, strata, psu, roster, key, num, den, base))
    rows.extend(_rows_for_median(d, w, strata, psu, roster, deflator, base))
    return rows


def run() -> None:
    inpc = pl.read_csv(INPC)
    deflators = dict(zip(inpc["quarter"], inpc["deflator"]))
    approx = dict(zip(inpc["quarter"], inpc["approx"]))
    panel = pl.scan_parquet(PANEL)
    quarters = sorted(panel.select("quarter").unique().collect()["quarter"])

    all_rows: list[dict] = []
    for qk in quarters:
        if qk not in deflators:
            print(f"[indicators] {qk}: sin INPC, ingreso real omitido", flush=True)
        dq = (
            panel.filter(pl.col("quarter") == qk)
            .select(
                "ent", "sex", "clase1", "clase2", "emp_ppal", "tue_ppal", "sub_o",
                "c_inac5c", "ingocup", "ing_x_hrs", "fac", "est_d", "upm", "edition",
            )
            .collect()
            .to_pandas()
        )
        edition = dq["edition"].iloc[0]
        defl = deflators.get(qk, np.nan)
        meta = {"quarter": qk, "edition": edition, "deflator_approx": int(approx.get(qk, 0))}
        all_rows.extend(estimate_block(dq, defl, meta | {"ent": 0}))
        for ent, dent in dq.groupby("ent", sort=True):
            all_rows.extend(estimate_block(dent.reset_index(drop=True), defl, meta | {"ent": int(ent)}))
        print(f"[indicators] {qk}: listo ({len(all_rows):,} filas acumuladas)", flush=True)

    out = pd.DataFrame(all_rows)
    cols = [
        "quarter", "ent", "sexo", "indicador", "est", "se", "ci_low", "ci_high",
        "n", "edition", "deflator_approx",
    ]
    out[cols].to_csv(OUT, index=False, float_format="%.6g")
    print(f"[indicators] {len(out):,} filas → {OUT}", flush=True)


if __name__ == "__main__":
    run()
