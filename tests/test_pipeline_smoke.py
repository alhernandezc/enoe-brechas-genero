"""Smoke test del pipeline completo sobre datos sintéticos (sin red, sin microdatos).

Cubre: armonización (crosswalk + filtros) → indicadores (estimación de diseño
complejo) → salida tidy. Verifica que las tasas conocidas del generador se
recuperen dentro del IC.
"""

import numpy as np
import pandas as pd

from enoe.harmonize.build import harmonize_quarter, read_crosswalk
from enoe.indicators.build import estimate_block
from tests.synth import synth_quarter


def test_pipeline_on_synthetic(tmp_path):
    raw = synth_quarter(seed=42, n=6000, participation_f=0.45, participation_m=0.75)
    p = tmp_path / "2099q1.parquet"
    raw.write_parquet(p)

    panel = harmonize_quarter(p, read_crosswalk())
    assert panel.height > 5000  # solo se filtran c_res==2 (5%) y edades fuera de 15–98
    assert set(panel["sex"].unique().to_list()) == {1, 2}
    assert panel["edition"].unique().to_list() == ["ENOE"]

    rows = estimate_block(
        panel.to_pandas(), 1.0, {"quarter": "2099q1", "edition": "ENOE", "deflator_approx": 0, "ent": 0}
    )
    r = pd.DataFrame(rows)

    part_f = r[(r.indicador == "participacion") & (r.sexo == "mujeres")].iloc[0]
    part_m = r[(r.indicador == "participacion") & (r.sexo == "hombres")].iloc[0]
    assert part_f.ci_low < 0.45 < part_f.ci_high
    assert part_m.ci_low < 0.75 < part_m.ci_high

    gap = r[(r.indicador == "participacion") & (r.sexo == "brecha_fm")].iloc[0]
    assert gap.ci_low < -0.30 < gap.ci_high

    rates = r[r.indicador != "ing_hora_real_mediana"]
    rates = rates[rates.sexo != "brecha_fm"]
    assert ((rates.est >= 0) & (rates.est <= 1)).all()

    med = r[(r.indicador == "ing_hora_real_mediana") & (r.sexo == "total")].iloc[0]
    assert np.isfinite(med.est) and med.ci_low < med.est < med.ci_high
