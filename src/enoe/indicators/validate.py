"""Validación externa: nuestros indicadores vs. series publicadas independientes.

Referencia sin token: ILOSTAT (OIT), que procesa los microdatos de la ENOE por
su cuenta — una implementación independiente sobre la misma fuente. Universo
idéntico (15+). Se comparan tasa de participación y tasa de desocupación
(total/hombres/mujeres) en trimestres repartidos por toda la serie.

Tolerancia: 0.25 puntos porcentuales. ILOSTAT promedia 3 datos mensuales en
lugar de estimar el trimestre directo, así que no se espera igualdad exacta;
desviaciones mayores indican un error de procesamiento (filtros, pesos, universo).

Con INEGI_TOKEN definido se puede extender a los tabulados oficiales de INEGI
(TIL1, TD, TPE) — pendiente; ver reports/metodologia.md.

Salida: reports/validation.md
"""

from __future__ import annotations

import io

import polars as pl
import requests

from enoe import PROCESSED_DIR, REPO_DIR

OUT = REPO_DIR / "reports" / "validation.md"
TOL_PP = 0.25

ILO_FLOWS = {
    "participacion": "DF_EAP_DWAP_SEX_AGE_RT",
    "desocupacion": "DF_UNE_DEAP_SEX_AGE_RT",
}
SEX_MAP = {"SEX_T": "total", "SEX_M": "hombres", "SEX_F": "mujeres"}
CHECK_QUARTERS = ["2005q1", "2009q3", "2013q1", "2017q2", "2021q1", "2023q4", "2025q4"]


def fetch_ilostat(flow: str) -> pl.DataFrame:
    url = (
        f"https://sdmx.ilo.org/rest/data/ILO,{flow},1.0/"
        "MEX.Q..SEX_T+SEX_M+SEX_F.AGE_YTHADULT_YGE15"
        "?startPeriod=2005-Q1&format=csv"
    )
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    df = pl.read_csv(io.BytesIO(r.content))
    return df.select(
        pl.col("TIME_PERIOD")
        .str.to_lowercase()
        .str.replace("-q", "q")
        .alias("quarter"),
        pl.col("SEX").replace_strict(SEX_MAP, default=None).alias("sexo"),
        (pl.col("OBS_VALUE").cast(pl.Float64) / 100).alias("ilostat"),
    ).drop_nulls("sexo")


def run() -> None:
    ours = pl.read_csv(PROCESSED_DIR / "indicadores_enoe.csv").filter(
        (pl.col("ent") == 0) & pl.col("sexo").is_in(["total", "hombres", "mujeres"])
    )
    lines = [
        "# Validación externa de indicadores",
        "",
        "Comparación nacional vs. ILOSTAT (OIT), que procesa los microdatos ENOE de",
        "forma independiente (universo 15+, promedio de 3 meses). Tolerancia: "
        f"{TOL_PP} pp.",
        "",
        "| Trimestre | Indicador | Sexo | Nuestra (%) | ILOSTAT (%) | Δ (pp) | OK |",
        "|---|---|---|---|---|---|---|",
    ]
    n_fail = n_ok = 0
    for key, flow in ILO_FLOWS.items():
        ref = fetch_ilostat(flow)
        mine = ours.filter(pl.col("indicador") == key)
        joined = mine.join(ref, on=["quarter", "sexo"], how="inner").filter(
            pl.col("quarter").is_in(CHECK_QUARTERS)
        )
        for r in joined.sort("quarter", "sexo").iter_rows(named=True):
            delta_pp = (r["est"] - r["ilostat"]) * 100
            ok = abs(delta_pp) <= TOL_PP
            n_ok, n_fail = n_ok + ok, n_fail + (not ok)
            lines.append(
                f"| {r['quarter']} | {key} | {r['sexo']} | {r['est'] * 100:.2f} | "
                f"{r['ilostat'] * 100:.2f} | {delta_pp:+.2f} | {'✓' if ok else '✗'} |"
            )
    lines += [
        "",
        f"**Resultado: {n_ok} comparaciones dentro de tolerancia, {n_fail} fuera.**",
        "",
        "Toda desviación >0.25 pp se trata como bug hasta demostrar que es una",
        "diferencia de definición (véase la nota metodológica).",
    ]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines[-4:-2]))
    print(f"[validate] → {OUT}")
    if n_fail:
        raise SystemExit(f"{n_fail} comparaciones fuera de tolerancia")


if __name__ == "__main__":
    run()
