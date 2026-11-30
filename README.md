# Observatorio de Energía y Clima — EnerAndes

Proyecto Integrado IV · IU Digital de Antioquia · Evidencia 3 · 2026-2

[![Pipeline de energía y clima](https://github.com/josedav-17/pi4-observatorio-energia-sys/actions/workflows/pipeline.yml/badge.svg)](https://github.com/josedav-17/pi4-observatorio-energia-sys/actions/workflows/pipeline.yml)

## Integrante y rotación de roles

| Integrante | Usuario GitHub | Semanas 1–4 | Semanas 5–7 |
|---|---|---|---|
| José David Cardona Mazo | `josedav17` | Data Engineer / líder técnico | BI Analyst / storyteller |

El rol de semanas 1–4 corresponde al registrado en las evidencias anteriores del repositorio. La actividad individual y las contribuciones de cada periodo se registran en [`docs/bitacoras/Cardona_Jose.md`](docs/bitacoras/Cardona_Jose.md). El historial de commits y PR se consulta directamente en GitHub; no se atribuyen aquí contribuciones que no estén verificadas.

## Objetivo

Integrar datos públicos del mercado eléctrico (XM), clima (IDEAM), ENSO (NOAA) y ventas de EnerAndes para observar riesgo hídrico, precio, demanda, generación y exposición comercial. El tablero y el informe describen asociaciones y escenarios estimados; no son pronósticos ni prueban causalidad.

## Arquitectura

```text
XM / IDEAM / NOAA / Excel EnerAndes
             │
             ▼
Extracción Python → Bronce (Parquet con linaje)
             │
             ▼
Limpieza Pandera → Plata (Parquet + cuarentena + reporte)
             │
             ▼
dbt build → Oro (DuckDB: hechos y dimensiones)
             ├── Dashboard interactivo Streamlit: dashboard/app.py
             ├── Informe PDF: docs/informe_final.pdf
             └── exportación Parquet: artefacto de GitHub Actions
```

GitHub Actions ejecuta el proceso diariamente (`schedule`) y bajo demanda (`workflow_dispatch`): extracción, limpieza/calidad, `dbt build`, `pytest`, exportación Parquet y generación del informe. Las fuentes XM, IDEAM y NOAA utilizadas no requieren credenciales. `.env` permanece ignorado por Git.

## Fuentes

| Fuente | Datos usados | Uso analítico |
|---|---|---|
| XM Sinergox | Precio de bolsa, demanda, volumen útil de embalses, aportes, generación y catálogo de recursos | Hechos horario, diario y de generación |
| IDEAM / Datos Abiertos | Precipitación y temperatura diaria en estaciones de Antioquia | Hecho climático diario |
| NOAA CPC | ONI trimestral móvil | Fase ENSO y análisis descriptivo de rezagos |
| EnerAndes | Excel mensual de ventas | Energía, valor registrado, municipio, segmento y tipo de compra |
| DIVIPOLA | Catálogo de municipios de Antioquia | Homologación de ventas y estaciones |

Las fuentes permanecen en sus granularidades originales o declaradas. La lluvia IDEAM es una aproximación por estaciones de Antioquia, no una medición agregada de cuencas hidrológicas.

## Cómo ejecutar

Requiere Python 3.11 o superior. En PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m src.pipeline
python -m src.transformar
python -m pytest
python -m src.export_gold
python -m src.generar_informe
python -m streamlit run dashboard/app.py
```

El insumo de ventas debe estar en `data/insumos/ventas_enerandes_2023_2026.xlsx`. Los extractores omiten archivos Bronce existentes; use `--forzar` cuando corresponda volver a consultar la fuente. `src.transformar` ejecuta la limpieza Plata, Pandera, reporte de calidad y `dbt build`.

`python -m streamlit run dashboard/app.py` inicia el dashboard en el navegador. La app consulta los Parquet Oro de `data/gold/parquet/` (incluidos como snapshot para Streamlit Cloud), la base local `data/gold/observatorio.duckdb` o la carpeta indicada por `GOLD_PARQUET_DIR`. El workflow publica `capa-oro-parquet` (un Parquet por tabla Oro) e `informe-hallazgos` (PDF). No se incluyen bases DuckDB ni datos Bronce/Plata en el repositorio.

## Calidad de datos

Pandera valida esquemas y reglas durante el proceso Plata; las filas no corregibles quedan en cuarentena con motivo. dbt comprueba llaves, unicidad, valores permitidos e integridad referencial en dimensiones y hechos. Los resultados detallados de la última ejecución están en [`docs/reporte_calidad.md`](docs/reporte_calidad.md); el perfil de entrada está en [`docs/perfilamiento.md`](docs/perfilamiento.md).

Hallazgos de perfilamiento que se tratan en las transformaciones:

- Ventas EnerAndes contienen filas exactas duplicadas y periodos con formatos distintos; Plata elimina duplicados y normaliza fechas.
- El catálogo XM tiene duplicados que se controlan antes de construir la dimensión de recursos.
- IDEAM puede tener ventanas sin observaciones. Un vacío de datos no se interpreta como lluvia cero.
- Los datos de 2026 son parciales; no deben compararse como un año completo.

## Dashboard

El dashboard se ejecuta con Streamlit desde `dashboard/app.py`, consulta la capa Oro y tiene filtros globales de fecha, municipio, segmento, tipo de compra y fase ENSO. Está organizado en seis pestañas para responder estas preguntas:

1. Riesgo hídrico: evolución del volumen útil y comparación disponible con episodios de El Niño.
2. Clima → precio: lluvia, ONI, precio de bolsa y correlaciones descriptivas para rezagos de 0 a 6 meses.
3. Matriz de generación: proporción hidráulica, térmica, solar, eólica y otras, contrastada por fase ENSO.
4. Demanda: patrón horario, por día de semana y por mes; hora pico de demanda promedio.
5. Impacto comercial: escenario de precio de bolsa sobre volumen contratado y concentración de energía marcada como Bolsa por municipio/segmento.
6. Pregunta propia: relación entre volumen útil y precio de bolsa, contextualizada por fase ENSO.

Capturas del dashboard Streamlit:

![Evolución del volumen útil de embalses](docs/dashboard.png)

![Escenario de impacto comercial](docs/dashboard_impacto.png)

La estimación comercial compara el precio de bolsa promedio mensual con el valor registrado en ventas tipo Contrato; no equivale al costo contable de compra ni incorpora perfiles horarios, coberturas o cargos. Correlación no implica causalidad. Las limitaciones completas se describen en el informe.

Dashboard publicado: [Abrir Observatorio de Energía y Clima en Streamlit](https://pi4-observatorio-energia-sysgit-mdfo2unay7tez9pv3io2hm.streamlit.app/).

La aplicación tiene filtros globales de periodo y dimensiones. La app publicada usa el snapshot Parquet de Oro incluido en `data/gold/parquet/`; las credenciales de las fuentes no se requieren para ejecutar el dashboard.

## Informe de hallazgos

Informe de 9 páginas dirigido a la gerencia de EnerAndes: [`docs/informe_final.pdf`](docs/informe_final.pdf). Se genera desde los datos Oro mediante `python -m src.generar_informe`.

## Hallazgos principales

Las cifras vigentes se calculan al generar el informe con la base Oro local. Como referencia del perfil disponible: Medellín concentra la mayor energía de ventas, la compra por Contrato representa cerca del 77,9 % del volumen de ventas integrado y la demanda promedio registra su pico en la hora 20. Revise las fechas de corte y filtros antes de usar estas referencias en decisiones.

## Uso de IA

Se usaron Gemini como apoyo para estructurar la guía de evidencias, y Copilot (asistente de programación en VS Code) como apoyo para implementar y documentar el dashboard, pruebas, automatización e informe. El equipo debe validar los cálculos contra la capa Oro y asumir la autoría y revisión del entregable; no se envían claves a modelos ni se almacenan secretos en el repositorio.

## Limitaciones y pendientes de entrega individual

- Los análisis de lluvia cubren estaciones IDEAM de Antioquia desde 2025 y no representan directamente la precipitación de cada cuenca.
- El historial XM de volumen útil se solicita desde 2015 para poder comparar episodios, sujeto a disponibilidad de la API. Compruebe la cobertura efectiva en el PDF y el reporte de calidad.
- El conjunto de datos disponible llega hasta septiembre de 2026; 2026 es parcial.
- Las recomendaciones son descriptivas y deben complementarse con contratos, cargos, curvas de demanda y validación financiera antes de cambiar la estrategia de compra.
- La evidencia de ejecuciones exitosas, el tag `final`, los commits/PR personales, la captura del tablero y el enlace de publicación requieren acciones reales desde la cuenta y el repositorio del estudiante. No se simulan en este README.

## Evidencias de GitHub Actions

Consulte la pestaña [Actions](https://github.com/josedav-17/pi4-observatorio-energia-sys/actions). La etiqueta `final` y el historial de ejecuciones deben verificarse en el repositorio público después de ejecutar y publicar los cambios.
