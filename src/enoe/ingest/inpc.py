"""INPC mensual → deflactor trimestral.

Fuente primaria: API de indicadores de INEGI (requiere token gratuito en la
variable de entorno INEGI_TOKEN; https://www.inegi.org.mx/app/desarrolladores/).
Respaldo sin token: Banco Mundial, Global Economic Monitor (CPTOTNSXN), que es
el propio INPC de INEGI re-basado (2010=100) y se actualiza mensualmente.
(La serie de la OCDE se descartó: dejó de actualizarse para México en 2024-07.)
Para deflactar solo importan los cocientes del índice, así que la base de la
serie es irrelevante; la base del deflactor se fija al último trimestre COMPLETO.

Si al trimestre más reciente le falta un mes (rezago de publicación), se acepta
con ≥2 meses y se marca approx=1.

Salida: data/processed/inpc.csv con columnas quarter, inpc, deflator, approx
(deflator = inpc_base / inpc: multiplica pesos corrientes → pesos de la base).
"""

from __future__ import annotations


import os

import polars as pl
import requests

from enoe import PROCESSED_DIR

OUT = PROCESSED_DIR / "inpc.csv"

INEGI_INDICATOR = "910392"  # INPC general, mensual (BIE)
INEGI_URL = (
    "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/"
    "INDICATOR/{ind}/es/0700/false/BIE/2.0/{token}?type=json"
)
WB_URL = (
    "https://api.worldbank.org/v2/country/MEX/indicator/CPTOTNSXN"
    "?format=json&frequency=M&per_page=1000&mrv=600"
)


def fetch_inegi(token: str) -> pl.DataFrame:
    r = requests.get(INEGI_URL.format(ind=INEGI_INDICATOR, token=token), timeout=60)
    r.raise_for_status()
    obs = r.json()["Series"][0]["OBSERVATIONS"]
    return pl.DataFrame(
        {
            "month": [o["TIME_PERIOD"] for o in obs],  # "2005/01"
            "inpc": [float(o["OBS_VALUE"]) for o in obs],
        }
    ).with_columns(pl.col("month").str.replace("/", "-"))


def fetch_worldbank() -> pl.DataFrame:
    r = requests.get(WB_URL, timeout=120)
    r.raise_for_status()
    obs = [o for o in r.json()[1] if "M" in o["date"]]  # descarta filas anuales
    return pl.DataFrame(
        {
            "month": [o["date"].replace("M", "-") for o in obs],  # "2026M02" → "2026-02"
            "inpc": [o["value"] for o in obs],
        }
    ).drop_nulls("inpc")


def to_quarterly(monthly: pl.DataFrame) -> pl.DataFrame:
    q = (
        monthly.with_columns(
            pl.col("month").str.slice(0, 4).cast(pl.Int32).alias("year"),
            ((pl.col("month").str.slice(5, 2).cast(pl.Int32) - 1) // 3 + 1).alias("qn"),
        )
        .group_by("year", "qn")
        .agg(pl.col("inpc").mean(), pl.len().alias("n_months"))
        .sort("year", "qn")
        .with_columns(
            (pl.col("year").cast(pl.Utf8) + "q" + pl.col("qn").cast(pl.Utf8)).alias("quarter"),
            (pl.col("n_months") < 3).cast(pl.Int8).alias("approx"),
        )
    )
    # trimestres intermedios deben estar completos; el último se acepta con ≥2 meses
    assert q.head(q.height - 1).filter(pl.col("n_months") < 3).height == 0, (
        "trimestre intermedio incompleto en la serie INPC"
    )
    q = q.filter(pl.col("n_months") >= 2).select("quarter", "inpc", "approx")
    base = q.filter(pl.col("approx") == 0).row(-1, named=True)
    return q.with_columns(
        (pl.lit(base["inpc"]) / pl.col("inpc")).alias("deflator"),
        pl.lit(base["quarter"]).alias("base_quarter"),
    )


def run() -> None:
    token = os.environ.get("INEGI_TOKEN")
    if token:
        monthly, source = fetch_inegi(token), "INEGI API (BIE)"
    else:
        monthly, source = fetch_worldbank(), "Banco Mundial GEM (INPC de INEGI, 2010=100)"
    quarterly = to_quarterly(monthly)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    quarterly.write_csv(OUT)
    print(
        f"[inpc] {quarterly.height} trimestres ({quarterly['quarter'][0]}–"
        f"{quarterly['quarter'][-1]}), base {quarterly['base_quarter'][0]}, fuente: {source}",
        flush=True,
    )


if __name__ == "__main__":
    run()
