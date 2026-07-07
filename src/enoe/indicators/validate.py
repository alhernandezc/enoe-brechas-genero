"""Validación externa: nuestros indicadores vs. cifras publicadas independientes.

Dos referencias:

A. **Anclas oficiales de INEGI** (Boletín de Indicador 97/26, ENOE 2025T4,
   publicado 2026-02-24; incluye el comparativo 2024T4). Es la vara definitiva:
   el pipeline debe reproducir el tabulado oficial al redondeo (±0.1 pp).

B. **ILOSTAT (OIT)**, que procesa los microdatos ENOE de forma independiente.
   Coincide a ±0.1 pp hasta 2019 y en desocupación toda la serie. Desde 2020
   su tasa de participación diverge sistemáticamente (+0.5 a +1.4 pp vs INEGI):
   verificamos que la divergencia es de la OIT y no nuestra, porque nuestras
   cifras post-2020 sí reproducen el boletín oficial de INEGI (sección A).
   Se reporta como comparación informativa con la divergencia documentada.

Salida: reports/validation.md. Falla (exit≠0) solo si una ancla INEGI no cuadra
o si ILOSTAT pre-2020/desocupación se sale de tolerancia.
"""

from __future__ import annotations

import io

import polars as pl
import requests

from enoe import PROCESSED_DIR, REPO_DIR

OUT = REPO_DIR / "reports" / "validation.md"
TOL_INEGI_PP = 0.1  # boletín publica a 1 decimal
TOL_ILO_PP = 0.25

# Boletín de Indicador 97/26 (INEGI, 2026-02-24), Cuadro 1 y resumen:
# https://www.inegi.org.mx/contenidos/saladeprensa/boletines/2026/ENOE/ENOE2026_02.pdf
INEGI_ANCHORS = [
    # (quarter, indicador, sexo, valor publicado en %)
    ("2025q4", "participacion", "total", 59.3),
    ("2025q4", "participacion", "mujeres", 45.8),
    ("2025q4", "participacion", "hombres", 74.6),
    ("2025q4", "desocupacion", "total", 2.5),
    ("2025q4", "desocupacion", "mujeres", 2.6),
    ("2025q4", "desocupacion", "hombres", 2.5),
    ("2025q4", "informalidad_til1", "total", 55.0),
    ("2025q4", "subocupacion", "total", 6.9),
    ("2024q4", "participacion", "total", 59.9),
    ("2024q4", "participacion", "mujeres", 46.4),
    ("2024q4", "participacion", "hombres", 75.3),
    ("2024q4", "desocupacion", "total", 2.6),
    ("2024q4", "informalidad_til1", "total", 54.5),
    ("2024q4", "subocupacion", "total", 8.2),
]

ILO_FLOWS = {
    "participacion": "DF_EAP_DWAP_SEX_AGE_RT",
    "desocupacion": "DF_UNE_DEAP_SEX_AGE_RT",
}
SEX_MAP = {"SEX_T": "total", "SEX_M": "hombres", "SEX_F": "mujeres"}
CHECK_QUARTERS = ["2005q1", "2009q3", "2013q1", "2017q2", "2021q1", "2023q4", "2025q4"]
ILO_DIVERGENCE_START = "2020q3"  # divergencia conocida OIT-INEGI en participación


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
        pl.col("TIME_PERIOD").str.to_lowercase().str.replace("-q", "q").alias("quarter"),
        pl.col("SEX").replace_strict(SEX_MAP, default=None).alias("sexo"),
        (pl.col("OBS_VALUE").cast(pl.Float64) / 100).alias("ilostat"),
    ).drop_nulls("sexo")


def run() -> None:
    ours = pl.read_csv(PROCESSED_DIR / "indicadores_enoe.csv").filter(
        (pl.col("ent") == 0) & pl.col("sexo").is_in(["total", "hombres", "mujeres"])
    )
    n_fail = 0
    lines = [
        "# Validación externa de indicadores",
        "",
        "## A. Anclas oficiales de INEGI (la vara definitiva)",
        "",
        "Boletín de Indicador 97/26 (ENOE 2025T4, publicado 2026-02-24), que incluye",
        f"el comparativo 2024T4. Tolerancia: {TOL_INEGI_PP} pp (el boletín publica a 1 decimal).",
        "",
        "| Trimestre | Indicador | Sexo | Nuestra (%) | INEGI (%) | Δ (pp) | OK |",
        "|---|---|---|---|---|---|---|",
    ]
    for qk, ind, sexo, pub in INEGI_ANCHORS:
        row = ours.filter(
            (pl.col("quarter") == qk) & (pl.col("indicador") == ind) & (pl.col("sexo") == sexo)
        )
        est = row["est"][0] * 100
        delta = est - pub
        ok = abs(delta) <= TOL_INEGI_PP
        n_fail += not ok
        lines.append(
            f"| {qk} | {ind} | {sexo} | {est:.2f} | {pub:.1f} | {delta:+.2f} | {'✓' if ok else '✗'} |"
        )

    lines += [
        "",
        "## B. ILOSTAT (OIT) — comparación informativa",
        "",
        "La OIT procesa los microdatos ENOE por su cuenta. Coincidencia esperada:",
        f"±{TOL_ILO_PP} pp hasta 2019 y en desocupación toda la serie. **Desde 2020T3 la",
        "participación de ILOSTAT diverge de INEGI (+0.5 a +1.4 pp, creciente); nuestras",
        "cifras post-2020 reproducen el boletín oficial de INEGI (sección A), así que la",
        "divergencia es del reprocesamiento de la OIT y se marca como conocida (†).**",
        "",
        "| Trimestre | Indicador | Sexo | Nuestra (%) | ILOSTAT (%) | Δ (pp) | OK |",
        "|---|---|---|---|---|---|---|",
    ]
    for key, flow in ILO_FLOWS.items():
        ref = fetch_ilostat(flow)
        mine = ours.filter(pl.col("indicador") == key)
        joined = mine.join(ref, on=["quarter", "sexo"], how="inner").filter(
            pl.col("quarter").is_in(CHECK_QUARTERS)
        )
        for r in joined.sort("quarter", "sexo").iter_rows(named=True):
            delta_pp = (r["est"] - r["ilostat"]) * 100
            known = key == "participacion" and r["quarter"] >= ILO_DIVERGENCE_START
            ok = abs(delta_pp) <= TOL_ILO_PP or known
            if not ok:
                n_fail += 1
            mark = "†" if known and abs(delta_pp) > TOL_ILO_PP else ("✓" if ok else "✗")
            lines.append(
                f"| {r['quarter']} | {key} | {r['sexo']} | {r['est'] * 100:.2f} | "
                f"{r['ilostat'] * 100:.2f} | {delta_pp:+.2f} | {mark} |"
            )
    lines += [
        "",
        "† divergencia conocida OIT↔INEGI post-2020 en participación (no es un defecto",
        "del pipeline; véase sección A y la nota metodológica).",
        "",
        f"**Resultado: {n_fail} comparaciones fuera de tolerancia.**",
    ]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(f"[validate] {n_fail} fuera de tolerancia → {OUT}")
    if n_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
