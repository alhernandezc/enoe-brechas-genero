# Nota metodológica

*Borrador de ingeniería, 2026-07-06. Las decisiones marcadas ⚠️ son defaults
razonables que requieren visto bueno de Adriana antes de cualquier publicación.*

## Fuente y universo

- Microdatos trimestrales de la ENOE (INEGI), tabla SDEM, 2005T1–2026T1
  (84 trimestres). Descarga verificada por manifiesto con hash sha256
  (`src/enoe/ingest/manifest_lock.csv`).
- Universo: personas de **15 a 98 años** con entrevista completa (`r_def==0`)
  y residentes (`c_res!=2`). El corte uniforme a 15+ absorbe la redefinición
  de edad mínima laboral (14→15 años) aplicando el mismo universo a toda la
  serie. `eda==99` (no especificado) se excluye.
- **Quiebre pandémico**: 2020T2 no existe en la serie (la ETOE telefónica no es
  comparable y se excluye por completo). 2020T3–2022T4 corresponde a la
  **ENOE-N** (levantamiento mixto); se marca con `edition="ENOE-N"` en los
  datos y con sombreado en toda gráfica. ⚠️ *Decisión: excluir ETOE en lugar de
  mostrarla como serie punteada.*

## Diseño muestral y estimación

- Diseño: estratificado (`est_d`/`est_d_tri`) por conglomerados (`upm`),
  ponderado con el factor de expansión trimestral (`fac`/`fac_tri`).
  La UPM se identifica como (estrato, upm): los códigos de upm se repiten entre
  estratos en vintages viejos (verificado empíricamente).
- Varianzas por **linealización de Taylor** con la aproximación de
  conglomerados últimos con reemplazo — equivalente a
  `svyset upm [pw=fac], strata(est_d)` en Stata. ⚠️ *Decisión: Taylor en vez de
  réplicas (BRR/bootstrap); INEGI no publica pesos replicados para ENOE.*
- Estratos con una sola UPM (8–16 por trimestre): ajuste tipo
  `survey.lonely.psu="adjust"` (desviación respecto a la media global).
- Estimación de dominios (entidad × sexo) con ceros fuera del dominio, de modo
  que la estructura completa de UPM entra a la varianza.
- La **brecha F−M de tasas** se estima con linealización conjunta (captura la
  covarianza entre dominios por UPM compartidas). Validado por simulación
  (cobertura empírica del IC 95%: dentro de [0.90, 0.985]) y contra la librería
  `svy` (coincidencia a 1e-6 en EE; véase `tests/test_estimator.py`).
- **Medianas**: IC de Woodruff (1952). La brecha de medianas se reporta como
  (F−M)/M·100 con EE por propagación **asumiendo independencia** entre las
  medianas de mujeres y hombres. ⚠️ *Aproximación conocida: ignora la covarianza
  por UPM compartidas (típicamente pequeña). Alternativa exacta: bootstrap por
  réplicas de conglomerados, pendiente.*

## Indicadores (población 15+)

| Clave | Definición | Numerador / Denominador |
|---|---|---|
| participacion | Tasa de participación | PEA (`clase1==1`) / población 15+ |
| desocupacion | Tasa de desocupación | `clase2==2` / PEA |
| informalidad_til1 | Informalidad laboral (TIL1) | `emp_ppal==1` / ocupados |
| sector_informal_tosi1 | Ocupación en sector informal (TOSI1) | `tue_ppal==1` / ocupados |
| subocupacion | Subocupación | `sub_o==1` / ocupados |
| quehaceres_dom | Fuera de la PEA por quehaceres domésticos | `c_inac5c==2` / población 15+ |
| sin_ingreso_reportado | Ocupados sin ingreso reportado | `ingocup==0` / ocupados |
| ing_hora_real_mediana | Mediana del ingreso real por hora | `ing_x_hrs`·deflactor, ocupados con `ing_x_hrs>0` |
| brecha_ing_hora_pct | Brecha salarial por hora | (mediana F − mediana M)/mediana M·100 |

⚠️ *Decisiones pendientes de visto bueno:*
1. *TIL1 como medida principal de informalidad (TOSI1 se publica como
   complemento). INEGI define además TIL2/TOSI2 sobre población no agropecuaria;
   no se calculan en v1.*
2. *`quehaceres_dom` como proxy de carga de cuidados: la ENOE **no** tiene módulo
   de cuidados (eso es la ENUT). La etiqueta del código `c_inac5c==2` se verificó
   empíricamente (91–99% mujeres en toda la serie) contra la documentación de
   INEGI; el framing público es decisión de Adriana.*
3. *"Subocupación" como sustituto de "tiempo parcial involuntario".*

## Ingreso: advertencia de no respuesta

`ingocup==0` mezcla "no recibe ingresos" y "no especificado". Esa proporción
sube de ~16% (2005) a ~33% (2026) entre ocupados — la no respuesta de ingreso
en la ENOE es creciente y documentada. Por eso:
- las medianas se calculan solo entre quienes reportan (`ing_x_hrs>0`);
- `sin_ingreso_reportado` se publica como columna acompañante en todas las
  salidas;
- ⚠️ *no se imputa en v1 (la brecha con imputación es un análisis aparte).*

## Deflactor

INPC nacional mensual promediado al trimestre; base = último trimestre completo
(2025T4 en esta corrida). Fuente primaria: API de INEGI (token gratuito, vía
`INEGI_TOKEN`); respaldo sin token: Banco Mundial GEM (`CPTOTNSXN`), que
replica el INPC de INEGI (verificado contra la serie de la OCDE: crecimientos
idénticos a 4 decimales en el traslape). El trimestre corriente puede usar el
promedio de 2 meses si el tercero no está publicado (`deflator_approx=1`).
⚠️ *Decisión: INPC nacional (no por ciudad) para todas las entidades.*

## Validación externa

`make validate` corre dos comparaciones (resultado en `reports/validation.md`):

1. **Anclas oficiales de INEGI** (Boletín 97/26, ENOE 2025T4 + comparativo
   2024T4): participación, desocupación, TIL1 y subocupación, por sexo donde el
   boletín lo publica. El pipeline las reproduce al redondeo (±0.1 pp) — incluida
   TIL1 exacta (55.0%), lo que valida a la vez filtros, pesos y definiciones.
2. **ILOSTAT (OIT)**, procesamiento independiente de los mismos microdatos:
   coincide a ±0.1 pp hasta 2019 y en desocupación en toda la serie. Desde
   2020T3 la participación de la OIT diverge de INEGI (+0.5 a +1.4 pp,
   creciente). Diagnóstico hecho aquí: no es efecto de fac_tri vs fac_men
   (probado: 59.28 vs 59.32 en 2025T4) y nuestras cifras reproducen el boletín
   oficial, así que la divergencia proviene del reprocesamiento de la OIT
   (re-anclaje poblacional o recodificación de actividad). Documentada como
   conocida; quien compare series de participación post-2020 entre OIT e INEGI
   debe tenerla en cuenta.

## Reproducibilidad

`make reproduce` desde un clon limpio: descarga (~2.6 GB, ~40 min), caché
parquet (~1 GB), armonización, estimación (~10 min), figuras y dashboard.
Sin microdatos en git; los hashes de los zips de INEGI quedan en
`manifest_lock.csv`.
