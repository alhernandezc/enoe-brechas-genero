"""Gráficas exportables (ES) a partir de indicadores_enoe.csv.

Reglas de toda salida pública:
- "Fuente: elaboración propia con microdatos de la ENOE (INEGI)" en cada gráfica.
- El quiebre de la serie por la pandemia se marca SIEMPRE: 2020T2 no existe
  (ETOE telefónica, excluida) y 2020T3–2022T4 es ENOE-N (sombreado).
- IC 95% como banda cuando la escala lo permite.

Salida: outputs/figures/*.svg y *.png (tamaño apto para LinkedIn).
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import polars as pl

from enoe import OUTPUTS_DIR, PROCESSED_DIR, REPO_DIR

FIGDIR = OUTPUTS_DIR / "figures"
IND = PROCESSED_DIR / "indicadores_enoe.csv"
ENTIDADES = REPO_DIR / "data_dictionary" / "entidades.csv"

C_MUJERES = "#B0316E"
C_HOMBRES = "#20618F"
C_TOTAL = "#666666"
C_BRECHA = "#7B4B94"
ENOE_N_SPAN = (2020.5, 2023.0)  # 2020T3–2022T4 en eje de tiempo fraccional
FUENTE = "Fuente: elaboración propia con microdatos de la ENOE (INEGI). Bandas: IC 95%."

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linewidth": 0.5,
        "figure.facecolor": "white",
        "svg.fonttype": "none",
    }
)


def qnum(qs: pl.Series) -> np.ndarray:
    """'2005q1' → 2005.0, '2005q3' → 2005.5 (posición del trimestre en el año)."""
    y = qs.str.slice(0, 4).cast(pl.Int32).to_numpy()
    q = qs.str.slice(5, 1).cast(pl.Int32).to_numpy()
    return y + (q - 1) / 4


def load() -> pl.DataFrame:
    return pl.read_csv(IND).with_columns(pl.col("quarter").map_batches(qnum, pl.Float64).alias("t"))


def _with_gap(t: np.ndarray, *ys: np.ndarray) -> tuple[np.ndarray, ...]:
    """Inserta NaN en 2020T2 para que las líneas se corten en el hueco de la ETOE."""
    pos = np.searchsorted(t, 2020.25)
    t2 = np.insert(t, pos, 2020.25)
    return (t2, *[np.insert(y, pos, np.nan) for y in ys])


def _decorate(ax, title: str, ylabel: str, pct: bool = True):
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", pad=12)
    ax.set_ylabel(ylabel)
    ax.axvspan(*ENOE_N_SPAN, color="#000000", alpha=0.05, lw=0)
    lo, hi = ax.get_ylim()
    ax.text(2021.7, lo + 0.02 * (hi - lo), "ENOE-N", fontsize=8, color="#888888", ha="center")
    if pct:
        ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")


def _save(fig, name: str):
    FIGDIR.mkdir(parents=True, exist_ok=True)
    fig.text(0.01, 0.012, FUENTE, fontsize=7.5, color="#777777")
    for ext, dpi in (("svg", None), ("png", 200)):
        fig.savefig(FIGDIR / f"{name}.{ext}", dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"[viz] {name}", flush=True)


def _series(df: pl.DataFrame, indicador: str, sexo: str, ent: int = 0) -> pl.DataFrame:
    return df.filter(
        (pl.col("indicador") == indicador) & (pl.col("sexo") == sexo) & (pl.col("ent") == ent)
    ).sort("t")


def _lines_by_sex(df, indicador, title, ylabel, name, pct=True, scale=1.0):
    fig, ax = plt.subplots(figsize=(9, 5))
    for sexo, color, label in (
        ("mujeres", C_MUJERES, "Mujeres"),
        ("hombres", C_HOMBRES, "Hombres"),
    ):
        s = _series(df, indicador, sexo)
        t, est, lo, hi = _with_gap(
            s["t"].to_numpy(), s["est"].to_numpy() * scale,
            s["ci_low"].to_numpy() * scale, s["ci_high"].to_numpy() * scale,
        )
        ax.plot(t, est, color=color, lw=1.8, label=label)
        ax.fill_between(t, lo, hi, color=color, alpha=0.18, lw=0)
    _decorate(ax, title, ylabel, pct=pct)
    ax.legend(frameon=False, loc="best")
    _save(fig, name)


def fig_participacion(df):
    _lines_by_sex(
        df, "participacion",
        "Participación laboral en México, 2005–2026",
        "Tasa de participación (población 15+)", "participacion_por_sexo",
    )


def fig_informalidad(df):
    _lines_by_sex(
        df, "informalidad_til1",
        "Informalidad laboral por sexo (TIL1), 2005–2026",
        "Ocupación informal / ocupados", "informalidad_por_sexo",
    )


def fig_quehaceres(df):
    _lines_by_sex(
        df, "quehaceres_dom",
        "Fuera del mercado laboral por trabajo doméstico no remunerado",
        "Proporción de la población 15+", "quehaceres_por_sexo",
    )


def fig_desocupacion(df):
    _lines_by_sex(
        df, "desocupacion",
        "Desocupación por sexo, 2005–2026",
        "Desocupados / PEA", "desocupacion_por_sexo",
    )


def fig_ingreso_real(df):
    _lines_by_sex(
        df, "ing_hora_real_mediana",
        "Ingreso real por hora trabajada (mediana), 2005–2026",
        "Pesos por hora (precios del último trimestre)", "ingreso_real_por_sexo",
        pct=False,
    )


def fig_brecha_ingreso(df):
    s = _series(df, "brecha_ing_hora_pct", "brecha_fm")
    fig, ax = plt.subplots(figsize=(9, 5))
    t, est, lo, hi = _with_gap(
        s["t"].to_numpy(), s["est"].to_numpy(), s["ci_low"].to_numpy(), s["ci_high"].to_numpy()
    )
    ax.axhline(0, color="#333333", lw=0.8)
    ax.plot(t, est, color=C_BRECHA, lw=1.8)
    ax.fill_between(t, lo, hi, color=C_BRECHA, alpha=0.18, lw=0)
    _decorate(
        ax,
        "Brecha salarial de género por hora (mediana), 2005–2026",
        "(Mujeres − Hombres) / Hombres, %",
        pct=False,
    )
    _save(fig, "brecha_ingreso_por_hora")


def fig_brecha_participacion_estados(df):
    last_q = df.filter(pl.col("indicador") == "participacion")["quarter"].max()
    ent_names = dict(pl.read_csv(ENTIDADES).select("ent", "entidad").iter_rows())
    d = df.filter(
        (pl.col("indicador") == "participacion")
        & (pl.col("quarter") == last_q)
        & (pl.col("ent") > 0)
        & pl.col("sexo").is_in(["mujeres", "hombres"])
    ).pivot(values="est", index="ent", on="sexo").sort("mujeres")
    fig, ax = plt.subplots(figsize=(8, 10))
    y = np.arange(d.height)
    ax.hlines(y, d["mujeres"], d["hombres"], color="#CCCCCC", lw=1.6, zorder=1)
    ax.scatter(d["mujeres"], y, color=C_MUJERES, s=42, zorder=2, label="Mujeres")
    ax.scatter(d["hombres"], y, color=C_HOMBRES, s=42, zorder=2, label="Hombres")
    ax.set_yticks(y, [ent_names[e] for e in d["ent"]], fontsize=9)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.set_title(
        f"Participación laboral por sexo y entidad, {last_q[:4]}T{last_q[-1]}",
        loc="left", fontsize=13, fontweight="bold", pad=12,
    )
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="y", alpha=0)
    _save(fig, "brecha_participacion_estados")


def fig_covid_zoom(df):
    fig, ax = plt.subplots(figsize=(9, 5))
    for sexo, color, label in (("mujeres", C_MUJERES, "Mujeres"), ("hombres", C_HOMBRES, "Hombres")):
        s = _series(df, "participacion", sexo).filter(pl.col("t").is_between(2018.0, 2023.75))
        t, est, lo, hi = _with_gap(
            s["t"].to_numpy(), s["est"].to_numpy(), s["ci_low"].to_numpy(), s["ci_high"].to_numpy()
        )
        ax.plot(t, est, color=color, lw=2.0, label=label)
        ax.fill_between(t, lo, hi, color=color, alpha=0.18, lw=0)
    ax.axvline(2020.25, color="#999999", lw=1.0, ls=":")
    ax.annotate(
        "2020T2: sin levantamiento\ncomparable (ETOE)",
        xy=(2020.25, ax.get_ylim()[0]), xytext=(2018.3, ax.get_ylim()[0] + 0.01),
        fontsize=8, color="#666666",
    )
    _decorate(
        ax, "La pandemia y la participación laboral por sexo, 2018–2023",
        "Tasa de participación (población 15+)",
    )
    ax.legend(frameon=False, loc="lower right")
    _save(fig, "participacion_covid")


def run() -> None:
    df = load()
    for f in (
        fig_participacion, fig_informalidad, fig_quehaceres, fig_desocupacion,
        fig_ingreso_real, fig_brecha_ingreso, fig_brecha_participacion_estados, fig_covid_zoom,
    ):
        f(df)
    print(f"[viz] listo → {FIGDIR}", flush=True)


if __name__ == "__main__":
    run()
