from datetime import date

import pandas as pd

from dashboard.analytics import (
    business_impact,
    demand_patterns,
    filter_sales,
    lag_correlations,
    monthly_sales,
    sales_kpis,
)


def test_filtros_de_ventas_respetan_fecha_y_municipio():
    sales = pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-02-01", "2025-02-01"]),
        "municipio": ["Medellin", "Medellin", "Bello"],
        "segmento": ["Residencial"] * 3,
        "tipo_compra": ["Contrato", "Bolsa", "Contrato"],
        "energia_kwh": [100, 200, 300],
        "valor_cop": [1000, 4000, 3000],
        "clientes": [1, 1, 1],
    })

    filtered = filter_sales(sales, date(2025, 2, 1), date(2025, 2, 28), municipio="Medellin")

    assert filtered["fecha"].dt.strftime("%Y-%m").tolist() == ["2025-02"]
    assert filtered["energia_kwh"].sum() == 200


def test_ventas_mensuales_y_kpis_se_calculan_sobre_la_seleccion():
    sales = pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-02-01"]),
        "municipio": ["Medellin", "Bello", "Bello"],
        "tipo_compra": ["Contrato", "Bolsa", "Contrato"],
        "energia_kwh": [100, 100, 200],
        "valor_cop": [1000, 2000, 4000],
    })

    monthly = monthly_sales(sales)
    kpis = sales_kpis(sales)

    assert monthly["mes"].dt.strftime("%Y-%m").tolist() == ["2025-01", "2025-02"]
    assert monthly["energia_kwh"].tolist() == [200, 200]
    assert kpis["precio_medio_cop_kwh"] == 17.5
    assert kpis["participacion_bolsa_pct"] == 25


def test_correlaciones_miden_rezago_entre_senal_y_precio_futuro():
    monthly = pd.DataFrame({
        "mes": pd.date_range("2025-01-01", periods=4, freq="MS"),
        "oni": [1.0, 2.0, 3.0, 4.0],
        "precipitacion_media_mm": [4.0, 3.0, 2.0, 1.0],
        "precio_cop_kwh": [10.0, 20.0, 30.0, 40.0],
    })

    correlations = lag_correlations(monthly, max_lag=1).set_index("rezago_meses")

    assert correlations.loc[1, "correlacion_oni"] == 1
    assert correlations.loc[1, "correlacion_lluvia"] == -1
    assert correlations.loc[1, "meses_utilizados"] == 3


def test_patrones_de_demanda_identifican_hora_pico():
    market = pd.DataFrame({
        "hora": [1, 1, 2, 2],
        "demanda_kwh": [10, 12, 20, 22],
        "precio_cop_kwh": [100, 110, 150, 160],
        "dia_semana": [1, 2, 1, 2],
        "mes": [1, 1, 2, 2],
    })

    patterns = demand_patterns(market)

    assert patterns["peak_hour"] == 2
    assert patterns["hour"]["demanda_kwh"].tolist() == [11, 21]


def test_impacto_compara_el_precio_de_bolsa_con_valor_de_contrato():
    sales = pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-01-01"]),
        "tipo_compra": ["Contrato", "Bolsa"],
        "energia_kwh": [100, 20],
        "valor_cop": [1000, 400],
    })
    market = pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-01-02"]),
        "precio_cop_kwh": [15, 25],
    })

    impact = business_impact(sales, market).iloc[0]

    assert impact["precio_bolsa_cop_kwh"] == 20
    assert impact["costo_bolsa_estimado_cop"] == 2000
    assert impact["variacion_estimacion_cop"] == 1000
