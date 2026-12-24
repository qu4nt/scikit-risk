# Galería de ejemplos

Esta galería reúne informes de referencia renderizados con Quarto para los
modelos de ejemplo de scikit-risk. Los artefactos están pregenerados y
versionados; la compilación de Zensical no ejecuta Quarto. También puede
consultar la [galería en inglés](../examples.md) para ver notas ampliadas y la
lista completa de ejemplos ejecutables.

## Informes de referencia publicados

### Miller Contract Bidding Model

[![Vista previa del informe Miller](../assets/reports/miller-report-preview.png)](../assets/reports/miller-report.html)

Informe de consultoría con ofertas de competidores en filas variables,
estadísticas de ganancia, métricas de riesgo, semáforo, sensibilidad,
diagrama tornado, escenarios declarados, procedencia y cita bibliográfica.

- **Descargas:** [informe HTML](../assets/reports/miller-report.html) ·
  [informe PDF](../assets/reports/miller-report.pdf)
- **Código fuente:** [modelo YAML](https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/source/model.yaml) ·
  [fuente Quarto](https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/miller/quarto-source)
- **Metadatos:** semilla `42`, `nsim=2000`, suma de comprobación
  `50d1825f9c40c5afdaca9be652d7df9c19ad68f9b88b585a5f60a1a484465a77`.
- **Interpretación:** la ganancia media es negativa (aproximadamente -1,152) y
  el percentil 5 se sitúa cerca de -3,639; el escenario de oferta agresiva
  mejora la ganancia cuando se gana el contrato, pero el costo del proyecto
  amplía la cola de pérdidas. Compare los escenarios `base`, `high_bid` y
  `costlier_project`.
- **Licencia y cita:** código y artefactos bajo BSD-3-Clause. Fuente:
  Albright, Winston & Zappe (2010), *Data Analysis and Decision Making with
  Microsoft Excel*, 4.ª ed., ejemplo de Miller.

### Camera Warranty Cost Model

[![Vista previa del informe Camera Warranty](../assets/reports/camera-warranty-report-preview.png)](../assets/reports/camera-warranty-report.pdf)

Informe sobre el costo de garantía de cámaras con vida útil Gamma, costo de
reemplazo lognormal, fallas dentro de la garantía y ganancia descontada.

- **Descarga:** [informe PDF](../assets/reports/camera-warranty-report.pdf)
- **Código fuente:** [modelo Python](https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/camera-warranty/source/camera_warranty.py) ·
  [fuente Quarto](https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/camera-warranty/quarto-source)
- **Metadatos:** semilla `42`, `nsim=5000`, suma de comprobación
  `35829371ae7ec84da161c77a4909498a44f2d5f891a85eb39b4fbbdbe7ab294d`.
- **Interpretación:** el VPN medio por garantía es aproximadamente 369 (mediana
  399); el percentil 5 es cercano a 219 y la CVaR inferior al 95% ronda 190.
  El informe permite comparar precio de garantía, período de cobertura y tasa
  de descuento.
- **Licencia y cita:** ejemplo original de scikit-risk bajo BSD-3-Clause;
  cite a scikit-risk maintainers (2026), *Camera warranty cost model example*.

### Investing for Retirement (Textbook §16.6)

[![Vista previa del informe Investing for Retirement](../assets/reports/retirement-planning-report-preview.png)](../assets/reports/retirement-planning-report.pdf)

Informe del modelo de ahorro para el retiro con escenarios históricos
amortiguados (1946–2007), efectivo final real y métricas de riesgo.

- **Descarga:** [informe PDF](../assets/reports/retirement-planning-report.pdf)
- **Código fuente:** [modelo Python](https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/retirement-planning/source/retirement_planning.py) ·
  [fuente Quarto](https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/retirement-planning/quarto-source)
- **Metadatos:** semilla `42`, `nsim=5000`, suma de comprobación
  `bfeda2a4299dc65faac9ee80c6349aad0bb160fc4ea5388c813170c19d4427ff`.
- **Interpretación:** la cartera con mayor peso en acciones presenta un efectivo
  final medio de aproximadamente 157,336 dólares de hoy (mediana 122,470), con
  un percentil 5 cercano a 40,012 y CVaR inferior al 95% de alrededor de
  30,849. Consulte la [guía en inglés](../guides/retirement-planning.md).
- **Licencia y cita:** ejercicio fuente de Albright, Winston & Zappe (2010),
  *Data Analysis and Decision Making with Microsoft Excel* (4.ª ed.),
  ejemplo 16.6, §16.3.3, p. 1014; implementación bajo BSD-3-Clause.

### Selling Condos at Blackstone Development (Textbook §16.9)

[![Vista previa del informe Selling Condos](../assets/reports/selling-condos-report-preview.png)](../assets/reports/selling-condos-report.pdf)

Informe del modelo de venta de condominios con demanda Poisson mensual,
tiempo de venta, bonificaciones y VPN descontado.

- **Descarga:** [informe PDF](../assets/reports/selling-condos-report.pdf)
- **Código fuente:** [modelo Python](https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/selling-condos/source/selling_condos.py) ·
  [fuente Quarto](https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/selling-condos/quarto-source)
- **Metadatos:** semilla `42`, `nsim=5000`, suma de comprobación
  `8cae21c0bcf56b7e8310a3c767547d5b5552c609104d32253225d0d63c7457d9`.
- **Interpretación:** el tiempo medio de venta es aproximadamente 24.5 meses y
  el VPN medio ronda 2.40 millones (mediana 2.44 millones); el percentil 5 del
  VPN es cercano a 1.98 millones. Consulte la
  [guía en inglés](../guides/selling-condos.md).
- **Licencia y cita:** ejercicio fuente de Albright, Winston & Zappe (2010),
  ejemplo 16.9, §16.4.2, p. 1030; implementación bajo BSD-3-Clause.

### March Madness (Textbook §16.11)

[![Vista previa del informe March Madness](../assets/reports/march-madness-report-preview.png)](../assets/reports/march-madness-report.pdf)

Informe del modelo del torneo NCAA 2009 de 64 equipos con diferenciales
normales, campeón, finalistas y semifinalistas.

- **Descarga:** [informe PDF](../assets/reports/march-madness-report.pdf)
- **Código fuente:** [modelo Python](https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/march-madness/source/march_madness.py) ·
  [fuente Quarto](https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/march-madness/quarto-source)
- **Metadatos:** semilla `42`, `nsim=5000`, suma de comprobación
  `b2b9a8687c2a3a401f55b5b0a5f04c2b2ddee87eca594017ced5d130a27b45ed`.
- **Interpretación:** cada torneo simula 63 partidos a partir de las
  calificaciones fijas. El script del ejemplo convierte los índices de campeón,
  finalistas y semifinalistas en probabilidades por equipo; el informe incluye
  resumen, riesgo y procedencia. Consulte la
  [guía en inglés](../guides/march-madness.md).
- **Licencia y cita:** ejercicio fuente de Albright, Winston & Zappe (2010),
  ejemplo 16.11, §16.5.2, p. 1039; implementación bajo BSD-3-Clause.

## Manuscrito académico de ejemplo

[![Vista previa del manuscrito académico Miller](../assets/manuscripts/miller-manuscript-preview.png)](../assets/manuscripts/miller-manuscript.html)

Manuscrito académico generado a partir del modelo de referencia de Miller con
la plantilla Quarto académica: título y resumen, introducción, métodos con
procedencia del modelo, resultados con referencias cruzadas a tablas y figuras,
discusión, conclusiones, apéndices de reproducibilidad y bibliografía `.bib`
con claves de cita.

- **Descargas:** [manuscrito HTML](../assets/manuscripts/miller-manuscript.html) ·
  [manuscrito PDF](../assets/manuscripts/miller-manuscript.pdf) ·
  [manuscrito DOCX](../assets/manuscripts/miller-manuscript.docx)
- **Código fuente:** [generador de ejemplo](https://github.com/qu4nt/scikit-risk/blob/main/examples/manuscripts/generate_miller_manuscript.py) ·
  [bundle del manuscrito](https://github.com/qu4nt/scikit-risk/tree/main/examples/manuscripts/miller)
- **Modo ejecutable opcional:** `uv sync --extra execute` y
  `uv run skrisk report examples/models/miller.yaml --output out/manuscript --audience academic --execute`
  ejecuta el modelo mediante un kernel de Jupyter en el entorno uv del proyecto.
  El modo predeterminado solo usa artefactos precalculados y nunca ejecuta
  código. Consulte la [guía de informes en inglés](../guides/reporting.md#academic-manuscripts).

## Licencia y regeneración

Los ejemplos y artefactos generados están bajo BSD-3-Clause. Los ejemplos de
libro de texto citan a Albright, Winston & Zappe (2010) y no redistribuyen el
texto, las figuras ni los libros de trabajo originales. Todos los informes
incluyen metadatos de cita, hash del modelo, semilla, `nsim`, suma de
comprobación, manifiesto y fuente Quarto completa.

Regeneración determinista:

```bash
uv run python scripts/generate_reference_reports.py --write
uv run python scripts/generate_reference_reports.py --check
uv run python scripts/generate_reference_reports.py --list
```

`--check` verifica metadatos, tablas, sumas de comprobación, catálogo y
secciones generadas de Quarto (ignorando campos de entorno) para detectar
desviaciones. La compilación de Zensical consume únicamente los artefactos ya
renderizados (no ejecuta Quarto). Consulte la
[guía de contribución a la documentación](../contributing.md) para el flujo
local y la verificación de CI.
