# Gender gaps in the Mexican labor market — 21 years of ENOE microdata

**One pipeline turns Mexico's official labor-force survey (~34 million person-records, 2005–2026) into decision-ready gender-gap indicators by state and quarter — participation, pay, informality, unpaid care — with an [interactive dashboard](https://alhernandezc.github.io/enoe-brechas-genero/dashboard/) and survey-design-correct uncertainty on every estimate.**

Analysis by [Adriana L. Hernández Castañeda](https://alhernandezc.github.io) · economist & demographer · [LinkedIn](https://www.linkedin.com/in/alhernandezc)

**[▶ Interactive dashboard](https://alhernandezc.github.io/enoe-brechas-genero/dashboard/)** · [Executive summary](#executive-summary) · [Methodology](reports/metodologia.md) · [External validation](reports/validation.md) · [Data dictionary](data_dictionary/indicadores.md)

![Labor-force participation by sex and state, 2026Q1](outputs/figures/brecha_participacion_estados.png)

## Background and overview

Mexico debates female labor-force participation policy — childcare, care infrastructure, labor reform — with statistics that are usually national, quarterly snapshots. But the gaps that matter are **local and structural**: the difference between a woman's labor market in Chiapas and in Colima is larger than the difference between Mexico and most OECD countries.

This project builds the missing measurement layer. It answers, for any state and any quarter since 2005:

1. How large is the gender gap in participation, unemployment, informality, underemployment, and hourly pay?
2. How much of women's non-participation is accounted for by unpaid domestic work?
3. How did the pandemic reshape each of these — and which "recoveries" are real vs. artifacts of the 2020 survey redesign?

Everything is reproducible from INEGI's public microdata with one command, and every estimate ships with a design-based standard error — so a policy team can tell a real change from survey noise.

## Data structure overview

| Layer | Content |
|---|---|
| **Source** | ENOE / ENOE-N microdata (INEGI): 84 quarters, 2005Q1–2026Q1, ~34M person-records, downloaded with sha256-verified manifests |
| **Harmonized panel** | one stable person-level schema across every survey vintage (documented crosswalk; 2020 redesign flagged, ETOE 2020Q2 excluded as non-comparable) |
| **Published table** | [`data/processed/indicadores_enoe.csv`](data/processed/indicadores_enoe.csv) — one row per **quarter × state (0 = national) × sex (women/men/total/gap) × indicator**: estimate, SE, 95% CI, sample n, survey edition |
| **Indicators** | participation · unemployment · informality (TIL1) · informal sector (TOSI1) · underemployment · out-of-LF due to unpaid domestic work · median real hourly earnings · gender pay gap · income non-response |
| **Uncertainty** | Taylor-linearized variances honoring ENOE's stratified two-stage design; estimator cross-validated against the `svy` library to 1e-6 and by simulated CI coverage |
| **Validation** | reproduces INEGI's official bulletin (97/26) within rounding; divergences vs. ILOSTAT post-2020 documented as ILO reprocessing ([details](reports/validation.md)) |

## Executive summary

**1. Women's participation is at a record — and still 29 points behind men.** Female labor-force participation reached **46.5% in late 2023**, the highest in the series, and stands at **45.2% vs. 74.0% for men** in 2026Q1. At the 2005→2026 pace (+5.3pp in 21 years), closing the gap would take generations, not sexenios.

**2. Geography is the story.** In 2026Q1, **31.4% of women in Chiapas participate vs. 80.8% of Chiapas men** — a 49-point gap in one state, while northern and coastal states run 20+ points higher for women. National averages hide most of the problem.

**3. The mechanism is measurable: unpaid care.** **38.3% of working-age women out of the labor force are out because of unpaid domestic work — vs. 4.1% of men.** Meanwhile informality is roughly *equal* by sex (55.3% vs. 54.4%): women aren't in worse jobs than men so much as kept out of jobs entirely.

**[▶ Explore all of it in the dashboard](https://alhernandezc.github.io/enoe-brechas-genero/dashboard/)** — every indicator, every state, every quarter, with confidence bands.

## Insights deep dive

### Participation: a record with an asterisk

![National participation by sex, 2005–2026](outputs/figures/participacion_por_sexo.png)

Female participation fell ~4pp in the 2020 shock and recovered to record levels by 2023 — but the shaded band matters: 2020Q3–2022Q4 comes from the redesigned ENOE-N and 2020Q2 (telephone survey) is excluded as non-comparable. This pipeline marks the break in every chart, so a "record recovery" claim can be separated from a survey-redesign artifact. Men's participation, meanwhile, has *declined* ~6pp over two decades — the gap narrows from both ends.

### The pay gap is smaller than the participation gap — and noisier

![Median hourly gender pay gap](outputs/figures/brecha_ingreso_por_hora.png)

The gap in **median real hourly earnings** has oscillated between 0 and −10% (two-decade average **−5.6%**, 2026Q1: **−4.0%**), far smaller than participation gaps. Two data-quality warnings travel with this series: income non-response has climbed from **19% to 33%** of the employed since 2005 (medians are over reporters only, and the non-response share is published alongside every estimate), and hourly medians condition on *being employed* — selection into work differs sharply by sex.

### Care work is the participation gap's engine room

![Out of labor force due to unpaid domestic work, by sex](outputs/figures/quehaceres_por_sexo.png)

The single largest measured reason women stay out: unpaid domestic work (**38.3% of women out of the LF vs. 4.1% of men**, 2026Q1). ENOE has no full care module (that's ENUT), so this proxy is documented and bounded in the [methodology note](reports/metodologia.md) — but its magnitude and stability make the policy target unambiguous.

## Recommendations

For a **policy or advocacy team**: target participation policy sub-nationally — the payoff of care infrastructure is largest where the participation gap is widest (south-southeast), and this table gives the state-by-quarter baseline to evaluate against. For a **newsroom or research desk**: any gender-gap claim sourced from national averages should be re-checked against state series before publication; the dashboard makes that a 30-second check. For **analysts reusing the data**: always carry the published SEs and the survey-edition flag — several apparent "trend changes" in 2020–2022 are design changes, not labor-market changes.

## Caveats and assumptions

The 2020Q2 telephone survey is excluded; ENOE-N quarters are flagged, never silently mixed. Income indicators inherit rising non-response (reported alongside). The care-work indicator is a documented proxy, not ENUT. No income imputation in v1; deflation uses the national INPC. Full list with rationale: [`reports/metodologia.md`](reports/metodologia.md).

## Reproduce it

Requires [uv](https://docs.astral.sh/uv/), ~4 GB disk, ~1 h first run. **No microdata are redistributed** — the pipeline downloads directly from INEGI (their open-use terms apply).

```bash
git clone https://github.com/alhernandezc/enoe-brechas-genero && cd enoe-brechas-genero
make reproduce   # ingest → harmonize → estimate → validate → figures → dashboard
make test        # estimator + pipeline tests
```

Code: MIT. Cite outputs as: *"Fuente: elaboración propia con microdatos de la ENOE (INEGI)."* Map geometries: Natural Earth.

---

## Resumen en español

Pipeline reproducible que convierte los microdatos trimestrales de la ENOE (INEGI, 2005T1–2026T1, ~34M de registros) en indicadores de brechas de género por trimestre, entidad y sexo, con errores estándar de diseño complejo y validación externa contra el boletín oficial de INEGI e ILOSTAT.

**Tres hallazgos:** (1) la participación femenina tocó su récord (46.5% en 2023T4; 45.2% vs 74.0% masculina en 2026T1) — y aún faltan ~29 puntos; (2) la geografía manda: en Chiapas participa el 31.4% de las mujeres vs 80.8% de los hombres; (3) el mecanismo es el trabajo de cuidados no remunerado: es la razón de inactividad del 38.3% de las mujeres fuera de la fuerza laboral (hombres: 4.1%), mientras la informalidad es casi idéntica por sexo (~55%).

**[▶ Tablero interactivo](https://alhernandezc.github.io/enoe-brechas-genero/dashboard/)** · [Nota metodológica](reports/metodologia.md) · [Validación](reports/validation.md) · [Diccionario de datos](data_dictionary/indicadores.md) · Reproducir: `make reproduce`.
