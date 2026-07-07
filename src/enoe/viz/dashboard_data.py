"""Genera dashboard/data.json a partir de indicadores_enoe.csv.

Estructura:
{
  "meta": {"last_quarter": "2026q1", "generated_from": "indicadores_enoe.csv",
            "indicadores": {clave: etiqueta}},
  "national": {indicador: {sexo: {"q": [...], "est": [...], "lo": [...], "hi": [...]}}},
  "states":   {indicador: {sexo: {"ent": [...], "est": [...], "lo": [...], "hi": [...]}}}  # último trimestre
  "state_names": {ent: nombre}
}
Los trimestres faltantes (2020q2/ETOE) simplemente no aparecen; el front
inserta el corte visual.
"""

from __future__ import annotations

import json

import polars as pl

from enoe import PROCESSED_DIR, REPO_DIR

IND = PROCESSED_DIR / "indicadores_enoe.csv"
OUT = REPO_DIR / "dashboard" / "data.json"

LABELS = {
    "participacion": "Tasa de participación laboral",
    "desocupacion": "Tasa de desocupación",
    "informalidad_til1": "Informalidad laboral (TIL1)",
    "sector_informal_tosi1": "Ocupación en el sector informal (TOSI1)",
    "subocupacion": "Tasa de subocupación",
    "quehaceres_dom": "Fuera de la PEA por trabajo doméstico",
    "sin_ingreso_reportado": "Ocupados sin ingreso reportado",
    "ing_hora_real_mediana": "Ingreso real por hora (mediana)",
    "brecha_ing_hora_pct": "Brecha salarial por hora (%)",
}
SEXES = ["total", "mujeres", "hombres", "brecha_fm"]


def _pack(d: pl.DataFrame, key_col: str) -> dict:
    return {
        "q" if key_col == "quarter" else "ent": d[key_col].to_list(),
        "est": [round(v, 6) if v is not None else None for v in d["est"]],
        "lo": [round(v, 6) if v is not None else None for v in d["ci_low"]],
        "hi": [round(v, 6) if v is not None else None for v in d["ci_high"]],
    }


def run() -> None:
    df = pl.read_csv(IND)
    last_q = df["quarter"].max()
    national: dict = {}
    states: dict = {}
    for ind in LABELS:
        national[ind], states[ind] = {}, {}
        for sexo in SEXES:
            nat = df.filter(
                (pl.col("indicador") == ind) & (pl.col("sexo") == sexo) & (pl.col("ent") == 0)
            ).sort("quarter")
            if nat.height:
                national[ind][sexo] = _pack(nat, "quarter")
            st = df.filter(
                (pl.col("indicador") == ind)
                & (pl.col("sexo") == sexo)
                & (pl.col("ent") > 0)
                & (pl.col("quarter") == last_q)
            ).sort("ent")
            if st.height:
                states[ind][sexo] = _pack(st, "ent")

    ent_names = dict(
        pl.read_csv(REPO_DIR / "data_dictionary" / "entidades.csv").select("ent", "entidad").iter_rows()
    )
    payload = {
        "meta": {"last_quarter": last_q, "indicadores": LABELS},
        "national": national,
        "states": states,
        "state_names": {str(k): v for k, v in ent_names.items()},
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    print(f"[dashboard] data.json ({OUT.stat().st_size / 1e3:.0f} KB) → {OUT}", flush=True)


if __name__ == "__main__":
    run()
