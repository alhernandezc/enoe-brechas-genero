"""Trimestre SDEM sintético para pruebas: mismas columnas crudas que un vintage
moderno (2023+), valores generados con estructura conocida. NO son datos reales."""

from __future__ import annotations

import numpy as np
import polars as pl

RAW_COLUMNS_2023 = [
    "r_def", "cve_ent", "est_d_tri", "upm", "fac_tri", "t_loc_tri", "c_res", "sex", "eda",
    "cs_p13_1", "clase1", "clase2", "pos_ocu", "emp_ppal", "tue_ppal", "sub_o", "c_inac5c",
    "ingocup", "ing_x_hrs", "hrsocup",
]


def synth_quarter(seed: int = 0, n: int = 4000, participation_f: float = 0.45,
                  participation_m: float = 0.75) -> pl.DataFrame:
    """Genera un trimestre con tasas de participación conocidas por sexo."""
    rng = np.random.default_rng(seed)
    ent = rng.integers(1, 33, n)
    est_d = ent * 100 + rng.integers(1, 4, n)  # 3 estratos por entidad
    upm = rng.integers(1, 9, n)  # 8 UPM por estrato
    sex = rng.choice([1, 2], n)
    eda = rng.integers(15, 90, n)
    p_part = np.where(sex == 2, participation_f, participation_m)
    pea = rng.uniform(size=n) < p_part
    desocupado = pea & (rng.uniform(size=n) < 0.04)
    ocupado = pea & ~desocupado
    informal = ocupado & (rng.uniform(size=n) < 0.55)
    ing_hora = np.where(ocupado, np.round(np.exp(rng.normal(3.6, 0.6, n)), 2), 0.0)
    sin_ing = ocupado & (rng.uniform(size=n) < 0.25)
    ing_hora = np.where(sin_ing, 0.0, ing_hora)
    quehaceres = ~pea & (sex == 2) & (rng.uniform(size=n) < 0.6)

    df = pl.DataFrame(
        {
            "r_def": np.zeros(n, dtype=int),
            "cve_ent": ent,
            "est_d_tri": est_d,
            "upm": upm,
            "fac_tri": np.round(rng.uniform(80, 300, n), 4),
            "t_loc_tri": rng.integers(1, 5, n),
            "c_res": rng.choice([1, 3], n, p=[0.95, 0.05]),
            "sex": sex,
            "eda": eda,
            "cs_p13_1": rng.integers(0, 10, n),
            "clase1": np.where(pea, 1, 2),
            "clase2": np.select([ocupado, desocupado], [1, 2], default=rng.choice([3, 4], n)),
            "pos_ocu": np.where(ocupado, rng.integers(1, 5, n), 0),
            "emp_ppal": np.select([informal, ocupado & ~informal], [1, 2], default=0),
            "tue_ppal": np.select([informal & (rng.uniform(size=n) < 0.5), ocupado], [1, 2], default=0),
            "sub_o": np.where(ocupado & (rng.uniform(size=n) < 0.08), 1, 0),
            "c_inac5c": np.select([quehaceres, ~pea], [2, 1], default=0),
            "ingocup": np.where(sin_ing, 0.0, np.round(ing_hora * 160, 0)),
            "ing_x_hrs": ing_hora,
            "hrsocup": np.where(ocupado, rng.integers(10, 60, n), 0),
        }
    )
    # la caché real es todo-texto; reproducimos eso
    return df.select([pl.col(c).cast(pl.Utf8) for c in RAW_COLUMNS_2023])
