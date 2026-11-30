from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.analytics import (
    business_impact,
    current_hydrology_periods,
    demand_patterns,
    filter_market,
    filter_sales,
    generation_mix,
    lag_correlations,
    monthly_climate_price,
    monthly_sales,
    open_gold_connection,
    own_question_summary,
    risk_concentration,
    sales_kpis,
    load_dashboard_frames,
)


st.set_page_config(page_title="Observatorio Energía y Clima", layout="wide")
st.title("Observatorio de Energía y Clima")
st.caption("EnerAndes · Indicadores descriptivos construidos desde la capa Oro")

try:
    connection = open_gold_connection()
except FileNotFoundError as error:
    st.error(str(error))
    st.info(
        "Ejecute el pipeline y descargue el artefacto de capa Oro, o configure "
        "GOLD_PARQUET_DIR con la carpeta de archivos Parquet."
    )
    st.stop()

try:
    frames = load_dashboard_frames(connection)
finally:
    connection.close()

sales = frames["sales"]
market = frames["market"]
hydrology = frames["hydrology"]
climate = frames["climate"]
generation = frames["generation"]

available_dates = pd.concat(
    [
        pd.to_datetime(frame["fecha"], errors="coerce")
        for frame in (sales, market, hydrology, climate, generation)
    ],
    ignore_index=True,
)
available_dates = available_dates.dropna()
if available_dates.empty:
    st.warning("La capa Oro no contiene fechas disponibles para mostrar.")
    st.stop()

minimum_date = available_dates.min().date()
maximum_date = available_dates.max().date()

with st.sidebar:
    st.header("Filtros")
    selected_dates = st.date_input(
        "Periodo",
        value=(minimum_date, maximum_date),
        min_value=minimum_date,
        max_value=maximum_date,
    )
    if (
        isinstance(selected_dates, tuple)
        and len(selected_dates) == 2
        and all(selected_dates)
    ):
        start_date, end_date = selected_dates
    elif (
        isinstance(selected_dates, tuple)
        and len(selected_dates) == 1
        and selected_dates[0]
    ):
        start_date = end_date = selected_dates[0]
    elif isinstance(selected_dates, tuple):
        start_date, end_date = minimum_date, maximum_date
    else:
        start_date = end_date = selected_dates

    def select_dimension(label: str, values: pd.Series) -> str | None:
        options = sorted(values.dropna().astype(str).unique().tolist())
        choice = st.selectbox(label, ["Todos", *options])
        return None if choice == "Todos" else choice

    municipio = select_dimension("Municipio", sales["municipio"])
    segmento = select_dimension("Segmento", sales["segmento"])
    tipo_compra = select_dimension("Tipo de compra", sales["tipo_compra"])
    fase_enso = select_dimension("Fase ENSO", market["fase_enso"])

filtered_sales = filter_sales(
    sales, start_date, end_date, municipio, segmento, tipo_compra
)
filtered_market = filter_market(market, start_date, end_date, fase_enso)
filtered_hydrology = filter_market(hydrology, start_date, end_date, fase_enso)
filtered_climate = climate.loc[
    pd.to_datetime(climate["fecha"]).dt.date.between(start_date, end_date)
].copy()
if municipio:
    filtered_climate = filtered_climate.loc[
        filtered_climate["municipio"] == municipio
    ]
filtered_generation = generation.loc[
    pd.to_datetime(generation["fecha"]).dt.date.between(start_date, end_date)
].copy()
if fase_enso:
    filtered_generation = filtered_generation.loc[
        filtered_generation["fase_enso"] == fase_enso
    ]

st.subheader("Resumen comercial")
kpis = sales_kpis(filtered_sales)
metric_columns = st.columns(4)
metric_columns[0].metric("Energía vendida", f"{kpis['energia_kwh']:,.0f} kWh")
metric_columns[1].metric("Valor registrado", f"$ {kpis['valor_cop']:,.0f}")
metric_columns[2].metric(
    "Precio medio registrado", f"$ {kpis['precio_medio_cop_kwh']:,.2f}/kWh"
)
metric_columns[3].metric(
    "Participación de Bolsa", f"{kpis['participacion_bolsa_pct']:.1f}%"
)

tab_hydrology, tab_climate, tab_generation, tab_demand, tab_impact, tab_question = st.tabs(
    [
        "1 · Riesgo hídrico",
        "2 · Clima y precio",
        "3 · Generación",
        "4 · Demanda",
        "5 · Impacto comercial",
        "6 · Pregunta propia",
    ]
)

with tab_hydrology:
    st.subheader("Disponibilidad hídrica")
    if filtered_hydrology.empty:
        st.info("No hay datos hidrológicos para los filtros seleccionados.")
    else:
        monthly_hydrology = filtered_hydrology.assign(
            mes=pd.to_datetime(filtered_hydrology["fecha"])
            .dt.to_period("M")
            .dt.to_timestamp()
        ).groupby("mes", as_index=False).agg(
            volumen_util_pct=("volumen_util_pct", "mean"),
            aportes_mwh=("aportes_mwh", "sum"),
        )
        st.line_chart(monthly_hydrology.set_index("mes")[["volumen_util_pct"]])
        st.bar_chart(monthly_hydrology.set_index("mes")[["aportes_mwh"]])
        st.caption(
            "El volumen útil es un indicador agregado; no representa por sí solo "
            "la disponibilidad de cada cuenca."
        )
        st.dataframe(current_hydrology_periods(filtered_hydrology), hide_index=True)

with tab_climate:
    st.subheader("Señales climáticas y precio de bolsa")
    monthly_climate = monthly_climate_price(filtered_market, filtered_climate)
    if monthly_climate.empty:
        st.info("No hay datos de mercado o clima para los filtros seleccionados.")
    else:
        st.line_chart(monthly_climate.set_index("mes")[["precio_cop_kwh", "oni"]])
        st.line_chart(monthly_climate.set_index("mes")[["precipitacion_media_mm"]])
        st.caption(
            "Las escalas de precio y ONI son distintas. Las correlaciones y rezagos "
            "son descriptivos, no demuestran causalidad."
        )
        st.dataframe(lag_correlations(monthly_climate), hide_index=True)

with tab_generation:
    st.subheader("Mezcla de generación por fase ENSO")
    mix = generation_mix(filtered_generation)
    if mix.empty:
        st.info("No hay datos de generación para los filtros seleccionados.")
    else:
        st.bar_chart(
            mix,
            x="categoria_generacion",
            y="proporcion_pct",
            color="fase_enso",
        )
        st.dataframe(mix, hide_index=True)

with tab_demand:
    st.subheader("Patrones de demanda")
    patterns = demand_patterns(filtered_market)
    if patterns["hour"].empty:
        st.info("No hay datos horarios para los filtros seleccionados.")
    else:
        st.metric("Hora pico promedio", f"{patterns['peak_hour']}:00")
        st.line_chart(patterns["hour"].set_index("hora")[["demanda_kwh"]])
        st.bar_chart(patterns["weekday"].set_index("dia")[["demanda_kwh"]])
        st.bar_chart(patterns["month"].set_index("mes")[["demanda_kwh"]])

with tab_impact:
    st.subheader("Exposición comercial y escenario de precio")
    impact = business_impact(filtered_sales, filtered_market)
    if impact.empty:
        st.info("No hay datos coincidentes de contratos y precio de bolsa.")
    else:
        st.line_chart(
            impact.set_index("mes")[
                ["precio_contrato_cop_kwh", "precio_bolsa_cop_kwh"]
            ]
        )
        st.bar_chart(impact.set_index("mes")[["variacion_estimacion_cop"]])
        st.caption(
            "El escenario valora la energía contratada al precio promedio de bolsa; "
            "no equivale al costo contable ni incorpora coberturas o cargos."
        )
        st.dataframe(impact, hide_index=True)
    concentration = risk_concentration(filtered_sales)
    st.markdown("**Concentración de energía comprada en Bolsa**")
    if concentration.empty:
        st.info("No hay energía de Bolsa para los filtros seleccionados.")
    else:
        top_risk = concentration.nlargest(10, "energia_bolsa_kwh").copy()
        top_risk["municipio_segmento"] = (
            top_risk["municipio"] + " · " + top_risk["segmento"]
        )
        st.bar_chart(top_risk.set_index("municipio_segmento")[["energia_bolsa_kwh"]])

with tab_question:
    st.subheader("Pregunta propia: ¿cómo se relacionan embalses y precio?")
    if filtered_market.empty:
        st.info("No hay datos de mercado para los filtros seleccionados.")
    else:
        monthly_question = filtered_market.assign(
            mes=pd.to_datetime(filtered_market["fecha"])
            .dt.to_period("M")
            .dt.to_timestamp()
        ).groupby("mes", as_index=False).agg(
            precio_cop_kwh=("precio_cop_kwh", "mean"),
            volumen_util_pct=("volumen_util_pct", "mean"),
            fase_enso=("fase_enso", "first"),
        )
        summary = own_question_summary(filtered_market)
        question_columns = st.columns(2)
        question_columns[0].metric(
            "Correlación precio-volumen útil",
            f"{summary['correlacion_precio_embalse']:.3f}",
        )
        question_columns[1].metric(
            "Observaciones horarias", f"{summary['observaciones']:,}"
        )
        st.scatter_chart(
            monthly_question,
            x="volumen_util_pct",
            y="precio_cop_kwh",
            color="fase_enso",
        )
        st.caption(
            "La asociación observada no prueba causalidad y puede variar con el "
            "periodo y la fase ENSO seleccionados."
        )
