"""Armonización: caché parquet por trimestre → panel de personas con esquema estable.

Reglas (documentadas en data_dictionary/ y en la nota metodológica):
- Universo: entrevistas completas (r_def==0), residentes (c_res!=2), 15 a 98 años.
  El corte a 15+ aplica el mismo universo en toda la serie y absorbe la
  redefinición de edad mínima laboral (14→15) por construcción.
- 2020T2 no existe (ETOE, encuesta telefónica no comparable; excluida del panel).
- Renombres entre vintages via data_dictionary/crosswalk.csv (fac→fac_tri,
  est_d→est_d_tri, ent→cve_ent, etc.): se toma la primera candidata presente.
- La edición del levantamiento queda en `edition` (ENOE / ENOE-N) para poder
  marcar el quiebre 2020T3–2022T4 en toda salida pública.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import polars as pl

from enoe import INTERIM_DIR, PROCESSED_DIR, REPO_DIR

CROSSWALK = REPO_DIR / "data_dictionary" / "crosswalk.csv"
OUT = PROCESSED_DIR / "sdem_harmonized.parquet"

# ENOE-N por rango de trimestres (verificado contra los patrones de URL de INEGI)
ENOE_N_RANGE = ("2020q3", "2022q4")

EDU_LEVELS = {
    # cs_p13_1 → nivel agregado (4 grupos); 99 → null
    0: "primaria_o_menos", 1: "primaria_o_menos", 2: "primaria_o_menos",
    3: "secundaria",
    4: "media_superior", 6: "media_superior",
    5: "superior", 7: "superior", 8: "superior", 9: "superior",
}


def read_crosswalk() -> dict[str, dict]:
    with open(CROSSWALK, newline="") as f:
        return {r["harmonized"]: r for r in csv.DictReader(f)}


def harmonize_quarter(path: Path, xwalk: dict[str, dict]) -> pl.DataFrame:
    qkey = path.stem  # p.ej. "2013q1"
    year, q = map(int, re.match(r"(\d{4})q(\d)", qkey).groups())
    lf = pl.scan_parquet(path)
    cols = lf.collect_schema().names()

    exprs: list[pl.Expr] = []
    for name, spec in xwalk.items():
        src = next((c for c in spec["candidates"].split("|") if c in cols), None)
        if src is None:
            raise ValueError(f"{qkey}: ninguna candidata {spec['candidates']} para '{name}'")
        e = pl.col(src).str.strip_chars()
        if spec["type"] == "int":
            e = e.cast(pl.Int32, strict=False)
        elif spec["type"] == "float":
            e = e.cast(pl.Float64, strict=False)
        exprs.append(e.alias(name))

    edition = "ENOE-N" if ENOE_N_RANGE[0] <= qkey <= ENOE_N_RANGE[1] else "ENOE"
    df = (
        lf.select(exprs)
        .filter(
            (pl.col("r_def") == 0)
            & (pl.col("c_res") != 2)
            & pl.col("sex").is_in([1, 2])
            & pl.col("eda").is_between(15, 98)
        )
        .with_columns(
            pl.lit(qkey).alias("quarter"),
            pl.lit(year, dtype=pl.Int32).alias("year"),
            pl.lit(q, dtype=pl.Int32).alias("q"),
            pl.lit(edition).alias("edition"),
            pl.col("cs_p13_1")
            .replace_strict(EDU_LEVELS, default=None, return_dtype=pl.Utf8)
            .alias("edu_nivel"),
        )
        .drop("r_def", "c_res")
        .collect()
    )
    # Sanidad: factor de expansión positivo y estrato/UPM presentes en todas las filas
    assert df.filter(pl.col("fac") <= 0).height == 0, f"{qkey}: fac<=0"
    assert df.filter(pl.col("est_d").is_null() | pl.col("upm").is_null()).height == 0, (
        f"{qkey}: est_d/upm nulos"
    )
    return df


def run() -> None:
    xwalk = read_crosswalk()
    paths = sorted(INTERIM_DIR.glob("sdem/*.parquet"))
    if not paths:
        raise SystemExit("Caché vacía: corre primero `make ingest`")
    frames = []
    for p in paths:
        df = harmonize_quarter(p, xwalk)
        frames.append(df)
        print(f"[harmonize] {p.stem}: {df.height:,} personas 15–98 en muestra", flush=True)
    panel = pl.concat(frames, how="vertical")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    panel.write_parquet(OUT, compression="zstd", compression_level=9)
    print(f"[harmonize] panel: {panel.height:,} filas × {panel.width} cols → {OUT}", flush=True)


if __name__ == "__main__":
    run()
