from __future__ import annotations

from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.barcharts import VerticalBarChart

from dashboard.analytics import (
    business_impact,
    current_hydrology_periods,
    demand_patterns,
    generation_mix,
    lag_correlations,
    load_dashboard_frames,
    monthly_climate_price,
    open_gold_connection,
    own_question_summary,
    risk_concentration,
    sales_kpis,
)
from src import config
from src.export_gold import GOLD_TABLES

BLUE = colors.HexColor("#153A5B")
TEAL = colors.HexColor("#118A8A")
PALE = colors.HexColor("#EAF2F6")
GRAY = colors.HexColor("#5C6670")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=25,
        leading=31,
        textColor=BLUE,
        alignment=TA_CENTER,
        spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="SectionTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=BLUE,
        spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="SubTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=TEAL,
        spaceBefore=7,
        spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="BodySmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="CoverText",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=12,
        leading=18,
        alignment=TA_CENTER,
        textColor=GRAY,
    ))
    return styles


def _paragraph(text: str, style):
    return Paragraph(text, style)


def _table(rows: list[list[object]], widths=None) -> Table:
    rendered = [
        [Paragraph(str(value), getSampleStyleSheet()["BodyText"]) for value in row]
        for row in rows
    ]
    table = Table(rendered, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C7D2D9")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _bar_chart(
    title: str,
    labels: list[str],
    series: list[tuple[str, list[float]]],
    y_label: str,
    width: int = 510,
    height: int = 205,
) -> Drawing:
    drawing = Drawing(width, height)
    drawing.add(String(4, height - 14, title, fontName="Helvetica-Bold", fontSize=9, fillColor=BLUE))
    if not labels or not series:
        drawing.add(String(12, height / 2, "Sin observaciones para este periodo.", fontSize=9, fillColor=GRAY))
        return drawing

    chart = VerticalBarChart()
    chart.x = 48
    chart.y = 42
    chart.width = width - 70
    chart.height = height - 72
    chart.data = [tuple(values) for _, values in series]
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.angle = 25 if len(labels) > 7 else 0
    chart.categoryAxis.labels.boxAnchor = "ne" if len(labels) > 7 else "n"
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labelTextFormat = "%.0f"
    chart.valueAxis.valueMin = min(0, min(min(values) for _, values in series))
    chart.valueAxis.valueMax = max(max(values) for _, values in series) * 1.15 or 1
    chart.valueAxis.valueStep = max(1, (chart.valueAxis.valueMax - chart.valueAxis.valueMin) / 4)
    chart.groupSpacing = 8
    chart.barSpacing = 2
    chart.bars[0].fillColor = TEAL
    if len(series) > 1:
        palette = [TEAL, colors.HexColor("#E39A37"), colors.HexColor("#7496C2"), colors.HexColor("#A7B95C")]
        for index, _ in enumerate(series):
            chart.bars[index].fillColor = palette[index % len(palette)]
    if len(series) > 1:
        chart.categoryAxis.labels.dx = 0
        chart.categoryAxis.labels.dy = -2
        chart.valueAxis.visibleGrid = True
        drawing.add(chart)
        legend = Table(
            [[name for name, _ in series]],
            colWidths=[width / len(series)] * len(series),
            hAlign="CENTER",
        )
        legend.setStyle(TableStyle([
            ("TEXTCOLOR", (0, 0), (-1, -1), GRAY),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ]))
        drawing.add(String(45, 17, "  |  ".join(name for name, _ in series), fontSize=7, fillColor=GRAY))
    else:
        drawing.add(chart)
    drawing.add(String(2, 25, y_label, fontName="Helvetica", fontSize=7, fillColor=GRAY))
    return drawing


def _page_number(canvas, document):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D4DEE4"))
    canvas.line(0.65 * inch, 0.55 * inch, 7.85 * inch, 0.55 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GRAY)
    canvas.drawString(0.65 * inch, 0.36 * inch, "EnerAndes | Observatorio de Energía y Clima")
    canvas.drawRightString(7.85 * inch, 0.36 * inch, f"{document.page}")
    canvas.restoreState()


def _fmt(value, decimals: int = 1) -> str:
    if value is None or pd.isna(value):
        return "Sin observaciones"
    return f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_report(destination: Path | str | None = None) -> Path:
    destination = Path(destination) if destination else config.RAIZ / "docs" / "informe_final.pdf"
    destination.parent.mkdir(parents=True, exist_ok=True)

    connection = open_gold_connection()
    try:
        frames = load_dashboard_frames(connection)
        table_counts = {
            table: int(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
            for table in GOLD_TABLES
        }
    finally:
        connection.close()

    sales = frames["sales"]
    market = frames["market"]
    climate = frames["climate"]
    hydrology = frames["hydrology"]
    generation = frames["generation"]
    kpis = sales_kpis(sales)
    periods = current_hydrology_periods(hydrology)
    monthly = monthly_climate_price(market, climate)
    lags = lag_correlations(monthly)
    mix = generation_mix(generation)
    demand = demand_patterns(market)
    impact = business_impact(sales, market)
    concentration = risk_concentration(sales)
    own = own_question_summary(market)

    styles = _styles()
    body = styles["BodySmall"]
    story = [
        Spacer(1, 1.05 * inch),
        _paragraph("OBSERVATORIO DE<br/>ENERGÍA Y CLIMA", styles["ReportTitle"]),
        _paragraph("Hallazgos y recomendaciones para la gerencia de EnerAndes S.A.S. E.S.P.", styles["CoverText"]),
        Spacer(1, 0.5 * inch),
        _paragraph("INFORME FINAL · EVIDENCIA 3 · 2026-2", styles["SubTitle"]),
        Spacer(1, 0.25 * inch),
        _paragraph(
            f"Periodo de ventas: {sales['fecha'].min():%d/%m/%Y} a {sales['fecha'].max():%d/%m/%Y}<br/>"
            f"Periodo de mercado: {market['fecha'].min():%d/%m/%Y} a {market['fecha'].max():%d/%m/%Y}<br/>"
            f"Generado con {len(GOLD_TABLES)} tablas de la capa Oro.",
            styles["CoverText"],
        ),
        Spacer(1, 0.55 * inch),
        _table([
            ["Indicador de ventas", "Resultado observado"],
            ["Energía integrada", f"{_fmt(kpis['energia_kwh'], 0)} kWh"],
            ["Valor registrado", f"$ {_fmt(kpis['valor_cop'], 0)} COP"],
            ["Proporción de energía tipo Bolsa", f"{_fmt(kpis['participacion_bolsa_pct'], 1)} %"],
            ["Municipios cubiertos", str(kpis["municipios"])],
        ], [3.2 * inch, 3.2 * inch]),
        Spacer(1, 0.4 * inch),
        _paragraph(
            "Este informe integra registros de XM, IDEAM, NOAA, EnerAndes y DIVIPOLA. "
            "Sus resultados describen la cobertura procesada y no sustituyen análisis "
            "financieros, hidrológicos o de contratación.",
            styles["CoverText"],
        ),
        PageBreak(),
    ]

    story.extend([
        _paragraph("Resumen ejecutivo, arquitectura y calidad", styles["SectionTitle"]),
        _paragraph(
            f"En el periodo analizado se integraron {_fmt(kpis['energia_kwh'], 0)} kWh en "
            f"{kpis['municipios']} municipios. La proporción marcada como compra en Bolsa "
            f"es {_fmt(kpis['participacion_bolsa_pct'], 1)} %. Este indicador describe el "
            "campo tipo de compra de EnerAndes; no es una recomendación de cobertura óptima.",
            body,
        ),
        _paragraph(
            "La arquitectura extrae datos abiertos y el archivo interno hacia Bronce, aplica "
            "limpieza Pandera y cuarentena en Plata, y construye dimensiones y hechos con dbt "
            "en DuckDB Oro. GitHub Actions programa este flujo, ejecuta pytest y publica "
            "Parquet para reutilizarlo en el tablero.",
            body,
        ),
        _paragraph("Volumen de datos por tabla de Oro", styles["SubTitle"]),
        _table(
            [["Tabla", "Filas"]] + [[table, f"{count:,}"] for table, count in table_counts.items()],
            [4.5 * inch, 1.5 * inch],
        ),
        Spacer(1, 8),
        _paragraph(
            "Controles aplicados: formatos de periodo y unidades, homologación municipal, "
            "eliminación de duplicados exactos, reglas de dominio y llaves dbt. La cuarentena "
            "conserva filas no corregibles; los periodos sin lectura IDEAM se mantienen como "
            "faltantes. Consulte docs/reporte_calidad.md para los conteos de la ejecución.",
            body,
        ),
        _paragraph(
            f"Rango hidrológico disponible en Oro: {hydrology['fecha'].min():%d/%m/%Y} a "
            f"{hydrology['fecha'].max():%d/%m/%Y}. Rango IDEAM: "
            f"{climate['fecha'].min():%d/%m/%Y} a {climate['fecha'].max():%d/%m/%Y}.",
            body,
        ),
        PageBreak(),
    ])

    annual_hydro = hydrology.dropna(subset=["volumen_util_pct"]).assign(
        anio=pd.to_datetime(hydrology["fecha"]).dt.year
    ).groupby("anio")["volumen_util_pct"].mean()
    hydro_labels = [str(year) for year in annual_hydro.index]
    hydro_values = [float(value) for value in annual_hydro.values]
    period_rows = [["Episodio", "Días", "Volumen medio", "Mínimo"]] + [
        [
            row.periodo,
            f"{row.dias_disponibles:,}",
            _fmt(row.volumen_medio_pct, 1),
            _fmt(row.volumen_minimo_pct, 1),
        ]
        for row in periods.itertuples(index=False)
    ]
    story.extend([
        _paragraph("1. Riesgo hídrico", styles["SectionTitle"]),
        _paragraph(
            "La serie diaria permite observar la trayectoria del volumen útil y contrastar "
            "promedios anuales con los episodios indicados por el reto. La comparación solo "
            "es válida para años con observaciones; una ausencia de lectura no se trata como cero.",
            body,
        ),
        _bar_chart("Volumen útil medio anual (%)", hydro_labels, [("Volumen útil", hydro_values)], "%"),
        _table(period_rows, [2.4 * inch, 1.0 * inch, 1.45 * inch, 1.15 * inch]),
        _paragraph(
            "Hallazgo: revise el valor mínimo y el promedio de cada episodio en la tabla. "
            "La cobertura efectiva decide si la comparación con 2015–2016 y 2023–2024 es "
            "concluyente; si la API no devuelve un episodio, el informe lo deja explícitamente "
            "sin observaciones.",
            body,
        ),
        PageBreak(),
    ])

    lag_labels = [str(int(value)) for value in lags["rezago_meses"]]
    story.extend([
        _paragraph("2. Clima → precio", styles["SectionTitle"]),
        _paragraph(
            f"Se compararon ONI mensual, precipitación media reportada por estación y precio "
            f"medio horario de bolsa agregados a mes. IDEAM cubre {len(climate):,} registros "
            "diarios y comienza en 2025, por lo que la muestra común con ONI y precio es más "
            "corta que la serie eléctrica.",
            body,
        ),
        _bar_chart(
            "Correlación de Pearson entre señal del mes y precio futuro",
            lag_labels,
            [
                ("ONI", [float(value) if pd.notna(value) else 0 for value in lags["correlacion_oni"]]),
                ("Lluvia", [float(value) if pd.notna(value) else 0 for value in lags["correlacion_lluvia"]]),
            ],
            "Coeficiente r",
        ),
        _table(
            [["Rezago (meses)", "r ONI-precio", "r lluvia-precio", "Meses usados"]]
            + [[
                str(int(row.rezago_meses)),
                _fmt(row.correlacion_oni, 2),
                _fmt(row.correlacion_lluvia, 2),
                str(row.meses_utilizados),
            ] for row in lags.itertuples(index=False)],
            [1.35 * inch, 1.55 * inch, 1.65 * inch, 1.45 * inch],
        ),
        _paragraph(
            "Hallazgo: el rezago se reporta como correlación exploratoria entre el valor del "
            "mes t y el precio de t + rezago. La muestra pequeña y las variables omitidas "
            "impiden atribuir causalidad o fijar un plazo predictivo.",
            body,
        ),
        PageBreak(),
    ])

    mix_pivot = mix.pivot_table(
        index="categoria_generacion",
        columns="fase_enso",
        values="proporcion_pct",
        aggfunc="sum",
        fill_value=0,
    )
    mix_total = generation.groupby(
        "categoria_generacion", as_index=False
    )["generacion_kwh"].sum()
    mix_total["participacion_pct"] = (
        mix_total["generacion_kwh"] / mix_total["generacion_kwh"].sum() * 100
    )
    phases = [phase for phase in ["El Niño", "Neutral", "La Niña", "Sin clasificación"] if phase in mix_pivot]
    mix_labels = list(mix_pivot.index)
    mix_series = [
        (phase, [float(value) for value in mix_pivot[phase].tolist()])
        for phase in phases
    ]
    story.extend([
        _paragraph("3. Matriz de generación", styles["SectionTitle"]),
        _paragraph(
            "La generación se agrupó en hidráulica, térmica, solar, eólica y otras fuentes, "
            "y se comparó por fase ENSO. La clasificación deriva del catálogo de XM; la categoría "
            "Otras conserva recursos que no encajan en las reglas anteriores.",
            body,
        ),
        _bar_chart(
            "Proporción de generación por categoría y fase ENSO",
            mix_labels,
            mix_series,
            "Proporción (%)",
        ),
        _table(
            [["Fuente agrupada", "Generación (kWh)", "Participación (%)"]]
            + [[
                str(row.categoria_generacion),
                _fmt(row.generacion_kwh, 0),
                _fmt(row.participacion_pct, 1),
            ] for row in mix_total.sort_values("generacion_kwh", ascending=False).itertuples(index=False)],
            [2.4 * inch, 2.0 * inch, 1.6 * inch],
        ),
        _paragraph(
            "Hallazgo: compare la participación hidráulica y térmica entre fases, junto con "
            "los días disponibles en cada fase. No debe interpretarse la diferencia como efecto "
            "causal de ENSO: disponibilidad, demanda y entrada de plantas también cambian.",
            body,
        ),
        PageBreak(),
    ])

    hour = demand["hour"]
    weekday = demand["weekday"]
    month = demand["month"]
    busiest_weekday = weekday.loc[weekday["demanda_kwh"].idxmax()]
    busiest_month = month.loc[month["demanda_kwh"].idxmax()]
    story.extend([
        _paragraph("4. Patrones de demanda", styles["SectionTitle"]),
        _paragraph(
            f"La hora pico del promedio observado es {demand['peak_hour']}:00. El gráfico "
            "muestra promedios horarios; las comparaciones de día de semana y mes se resumen "
            "en la tabla siguiente.",
            body,
        ),
        _table(
            [
                ["Patrón", "Pico observado", "Demanda promedio (kWh)"],
                ["Hora", f"{demand['peak_hour']}:00", _fmt(hour["demanda_kwh"].max(), 0)],
                ["Día de semana", str(busiest_weekday["dia"]), _fmt(busiest_weekday["demanda_kwh"], 0)],
                ["Mes", str(int(busiest_month["mes"])), _fmt(busiest_month["demanda_kwh"], 0)],
            ],
            [1.8 * inch, 1.7 * inch, 2.5 * inch],
        ),
        _bar_chart(
            "Demanda media por hora (kWh)",
            [str(int(value)) for value in hour["hora"]],
            [("Demanda", [float(value) for value in hour["demanda_kwh"]])],
            "kWh",
            height=135,
        ),
        _bar_chart(
            "Demanda media por día de semana (kWh)",
            [str(value) for value in weekday["dia"]],
            [("Demanda", [float(value) for value in weekday["demanda_kwh"]])],
            "kWh",
            height=135,
        ),
        _bar_chart(
            "Demanda media por mes (kWh)",
            [str(int(value)) for value in month["mes"]],
            [("Demanda", [float(value) for value in month["demanda_kwh"]])],
            "kWh",
            height=135,
        ),
        _paragraph(
            "Recomendación operativa: usar la hora pico como ventana de seguimiento de exposición "
            "y contrastarla con precio de bolsa antes de calendarizar compras o coberturas.",
            body,
        ),
        PageBreak(),
    ])

    impact_recent = impact.sort_values("mes").tail(12) if not impact.empty else impact
    top_exposure = concentration.groupby("municipio", as_index=False)["energia_bolsa_kwh"].sum().nlargest(8, "energia_bolsa_kwh")
    story.extend([
        _paragraph("5. Impacto potencial en EnerAndes", styles["SectionTitle"]),
        _paragraph(
            "El escenario revaloriza el volumen mensual etiquetado como Contrato al precio "
            "medio de bolsa del mismo mes. La base contractual usa el valor registrado en las "
            "ventas; no se presenta como costo contable ni ahorro realizado.",
            body,
        ),
        _bar_chart(
            "Diferencia estimada al valorar volumen contratado a precio de bolsa (COP)",
            [value.strftime("%Y-%m") for value in impact_recent["mes"]] if not impact_recent.empty else [],
            [("Bolsa estimada menos valor Contrato", [float(value) for value in impact_recent["variacion_estimacion_cop"]])] if not impact_recent.empty else [],
            "COP",
        ),
        _table(
            [["Municipio con energía marcada Bolsa", "Energía (kWh)"]]
            + [[str(row.municipio), _fmt(row.energia_bolsa_kwh, 0)] for row in top_exposure.itertuples(index=False)],
            [4.2 * inch, 1.8 * inch],
        ),
        _paragraph(
            f"En el conjunto integrado, {_fmt(kpis['participacion_bolsa_pct'], 1)} % de la energía "
            "está marcada como Bolsa. Priorice el seguimiento de municipios y segmentos con mayor "
            "energía expuesta; la lista puede cambiar con el periodo seleccionado.",
            body,
        ),
        PageBreak(),
    ])

    market_complete = market.dropna(subset=["volumen_util_pct", "precio_cop_kwh"]).copy()
    if market_complete.empty:
        own_pivot = pd.DataFrame()
    else:
        cuts = pd.qcut(market_complete["volumen_util_pct"], q=3, duplicates="drop")
        labels = ["Bajo", "Medio", "Alto"][:len(cuts.cat.categories)]
        market_complete["rango_embalse"] = cuts.cat.rename_categories(labels)
        own_buckets = market_complete.groupby(
            ["rango_embalse", "fase_enso"], observed=True, as_index=False
        )["precio_cop_kwh"].mean()
        own_pivot = own_buckets.pivot_table(
            index="rango_embalse",
            columns="fase_enso",
            values="precio_cop_kwh",
            fill_value=0,
            observed=True,
        )
    own_phases = [phase for phase in ["El Niño", "Neutral", "La Niña"] if phase in own_pivot]
    story.extend([
        _paragraph("6. Pregunta propia: ¿cómo se relacionan embalses y precio?", styles["SectionTitle"]),
        _paragraph(
            "Pregunta integradora: ¿cómo se relaciona el volumen útil de embalses reportado por "
            "XM con el precio de bolsa, al contextualizar las observaciones por la fase ENSO "
            "publicada por NOAA?",
            body,
        ),
        _bar_chart(
            "Precio medio de bolsa por tercil del volumen útil y fase ENSO",
            [str(value) for value in own_pivot.index] if not own_pivot.empty else [],
            [
                (phase, [float(value) for value in own_pivot[phase].tolist()])
                for phase in own_phases
            ],
            "COP/kWh",
        ),
        _table([
            ["Indicador", "Resultado"],
            ["Correlación precio-volumen útil", _fmt(own["correlacion_precio_embalse"], 2)],
            ["Observaciones horarias emparejadas", f"{own['observaciones']:,}"],
            ["Fases ENSO consideradas", ", ".join(sorted(market["fase_enso"].dropna().unique()))],
        ], [3.5 * inch, 2.5 * inch]),
        _paragraph(
            "Hallazgo: la correlación y los promedios por tercil describen asociación entre "
            "dos señales; no cuantifican causalidad ni sustituyen un modelo de riesgo con "
            "variables de oferta, demanda, combustible y restricciones.",
            body,
        ),
        PageBreak(),
    ])

    story.extend([
        _paragraph("Recomendaciones a gerencia y limitaciones", styles["SectionTitle"]),
        _paragraph("Acciones recomendadas", styles["SubTitle"]),
        _table([
            ["Prioridad", "Acción", "Evidencia que debe monitorearse"],
            ["1", "Definir alertas de revisión cuando baje el volumen útil y coincidan señales ENSO de El Niño; mantener revisión humana de datos faltantes.", "Serie diaria XM, fase NOAA y cobertura de observación."],
            ["2", "Evaluar por mes escenarios de contratación contra bolsa y validar el precio de referencia con el costo contractual real antes de ajustar coberturas.", "Diferencia estimada, energía contratada y energía marcada Bolsa."],
            ["3", "Priorizar municipios/segmentos con mayor energía expuesta a Bolsa y revisar su perfil horario y concentración.", "Energía Bolsa por municipio y segmento; demanda pico."],
            ["4", "Usar el análisis lluvia-precio como señal exploratoria; ampliar estaciones/cuencas y ventana temporal antes de fijar rezagos de planificación.", "Completitud IDEAM, ONI, precio y correlaciones por rezago."],
            ["5", "Revisar trimestralmente la mezcla de generación y los supuestos de categorización de combustibles.", "Participación por fuente y fase ENSO."],
        ], [0.55 * inch, 3.1 * inch, 2.35 * inch]),
        Spacer(1, 10),
        _paragraph("Limitaciones", styles["SubTitle"]),
        _paragraph(
            "1. La lluvia IDEAM procede de estaciones de Antioquia y no es una serie de precipitación por cuenca; su cobertura empieza en 2025. "
            "2. El historial de embalses depende de la disponibilidad efectiva de XM; las comparaciones sin datos se dejan vacías. "
            "3. Los datos de 2026 son parciales hasta la fecha final de extracción. "
            "4. El escenario comercial usa los valores observados en el Excel de ventas y el precio mensual medio de bolsa; no incluye costos contractuales de compra verificados, cargos, coberturas ni perfil horario. "
            "5. Correlación y fase ENSO no demuestran causalidad. "
            "6. La clasificación de recursos de generación depende del catálogo XM y de reglas por nombre de fuente.",
            body,
        ),
        _paragraph(
            "Siguiente paso: validar el escenario financiero con contratos y liquidaciones reales, "
            "y complementar el tablero con lluvia por cuenca y un modelo de escenarios que incluya "
            "disponibilidad hídrica, generación térmica, demanda y restricciones del sistema.",
            body,
        ),
    ])

    document = SimpleDocTemplate(
        str(destination),
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.72 * inch,
        title="Informe final — Observatorio de Energía y Clima",
        author="Equipo EnerAndes — José David Cardona Mazo",
    )
    document.build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return destination


def main() -> None:
    path = build_report()
    print(f"Informe generado: {path}")


if __name__ == "__main__":
    main()
