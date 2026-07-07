# Diccionario: `data/processed/indicadores_enoe.csv`

Una fila por `quarter × ent × sexo × indicador`.

| Columna | Tipo | Descripción |
|---|---|---|
| quarter | str | Trimestre, `2013q1` = 2013 T1. **2020q2 no existe** (ETOE excluida). |
| ent | int | Entidad federativa (claves INEGI 1–32; **0 = nacional**). Nombres en `entidades.csv`. |
| sexo | str | `total`, `mujeres`, `hombres` o `brecha_fm` (mujeres − hombres). |
| indicador | str | Clave del indicador (tabla abajo). |
| est | float | Estimación puntual (proporción 0–1; pesos de la base del INPC para ingreso; % para `brecha_ing_hora_pct`). |
| se | float | Error estándar (Taylor; Woodruff para medianas). |
| ci_low, ci_high | float | IC 95%. |
| n | int | Observaciones muestrales del denominador del dominio (sin ponderar). |
| edition | str | `ENOE` o `ENOE-N` (2020q3–2022q4, levantamiento pandémico). |
| deflator_approx | int | 1 si el INPC del trimestre promedió solo 2 meses (trimestre corriente). |

## Indicadores

| Clave | Universo del denominador | Lectura |
|---|---|---|
| participacion | Población 15+ | PEA / población |
| desocupacion | PEA | desocupados / PEA |
| informalidad_til1 | Ocupados | empleo informal (todas las modalidades) |
| sector_informal_tosi1 | Ocupados | ocupados en unidades del sector informal |
| subocupacion | Ocupados | quieren y pueden trabajar más horas |
| quehaceres_dom | Población 15+ | fuera de la PEA por trabajo doméstico no remunerado |
| sin_ingreso_reportado | Ocupados | `ingocup==0`: sin ingresos **o** no especificado (advertencia de no respuesta) |
| ing_hora_real_mediana | Ocupados con `ing_x_hrs>0` | pesos por hora a precios del trimestre base del INPC |
| brecha_ing_hora_pct | — | (mediana F − mediana M) / mediana M × 100; solo existe con `sexo=brecha_fm` |

Advertencias de uso en `reports/metodologia.md` (no respuesta de ingreso,
quiebre 2020, proxy de cuidados).
