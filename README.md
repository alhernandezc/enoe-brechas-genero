# Brechas de género en el mercado laboral mexicano (ENOE)

Pipeline reproducible que convierte los microdatos trimestrales de la ENOE
(INEGI, 2005T1–hoy) en indicadores de brechas de género por trimestre, entidad
federativa y sexo, con errores estándar de diseño complejo: participación,
desocupación, informalidad (TIL1/TOSI1), subocupación, trabajo doméstico no
remunerado como razón de inactividad, e ingreso real por hora (mediana) con su
brecha salarial.

**[Dashboard interactivo](dashboard/)** · **[Nota metodológica](reports/metodologia.md)** ·
**[Validación externa](reports/validation.md)** · **[Diccionario de datos](data_dictionary/)**

## Reproducir (un comando)

Requisitos: [uv](https://docs.astral.sh/uv/), ~4 GB de disco, ~1 h la primera vez.

```bash
git clone <repo> && cd enoe-brechas-genero
make reproduce
```

Eso descarga los 84 trimestres de INEGI (con hash sha256 registrado), construye
la caché parquet, armoniza vintages, estima los indicadores con varianzas de
diseño muestral, corre la validación externa contra ILOSTAT y genera figuras y
dashboard. Pasos individuales: `make ingest | inpc | harmonize | indicators |
validate | figures | dashboard | test`.

## Qué hay en cada capa

| Capa | Código | Salida |
|---|---|---|
| Ingesta | `src/enoe/ingest/` | `data/interim/sdem/*.parquet` (caché fiel, todo texto) |
| Armonización | `src/enoe/harmonize/` | `data/processed/sdem_harmonized.parquet` (esquema estable 2005–hoy) |
| Indicadores | `src/enoe/indicators/` | **`data/processed/indicadores_enoe.csv`** (publicable, versionado) |
| Visualización | `src/enoe/viz/` | `outputs/figures/*.{svg,png}`, `dashboard/` |

`indicadores_enoe.csv`: una fila por trimestre × entidad (0=nacional) × sexo
(total/mujeres/hombres/brecha_fm) × indicador, con estimación, EE, IC 95%, n
muestral y edición del levantamiento. Descripción completa en
`data_dictionary/indicadores.md`.

## Decisiones que hay que conocer antes de usar esto

- **2020T2 no existe** (ETOE telefónica, no comparable). 2020T3–2022T4 es
  ENOE-N y va marcado. Toda gráfica muestra el corte.
- La no respuesta de ingreso crece de ~16% a ~33% de los ocupados; las medianas
  son sobre quienes reportan y `sin_ingreso_reportado` acompaña siempre.
- Varianzas: Taylor, estratos `est_d`, UPM `(est_d, upm)`, pesos `fac`.
  Estimador validado contra la librería `svy` y por simulación de cobertura.
- Universo uniforme 15+ en toda la serie.

Detalle y justificación de cada decisión: [nota metodológica](reports/metodologia.md).

## Datos y licencias

- **Este repositorio no redistribuye microdatos.** El código los descarga
  directamente de INEGI; los términos de libre uso de INEGI aplican.
  Cita obligada en toda salida: *"Fuente: elaboración propia con microdatos de
  la ENOE (INEGI)"*.
- INPC: INEGI (vía API con `INEGI_TOKEN`) o Banco Mundial GEM como respaldo.
- Geometrías del mapa: Natural Earth (dominio público).
- Código: MIT.

---

## English summary

Reproducible pipeline turning Mexico's quarterly labor-force survey (ENOE,
INEGI, 2005Q1–present, ~34M person-records) into gender-gap indicators by
quarter × state × sex with complex-survey standard errors (Taylor
linearization; estimator cross-validated against the `svy` library and by
simulated CI coverage). Indicators: labor-force participation, unemployment,
informality (TIL1/TOSI1), underemployment, out-of-labor-force due to unpaid
domestic work, and median real hourly earnings with the gender wage gap
(Woodruff CIs). Handles the 2020 pandemic series break (ETOE excluded, ENOE-N
flagged) and all vintage schema changes via a documented crosswalk. One-command
reproduction: `make reproduce`. No microdata in the repo — download scripts
with sha256-locked manifests only. Outputs: a tidy published CSV, eight
publication-ready charts (Spanish labels), and a static dashboard.
