from __future__ import annotations

from datetime import date
from pathlib import Path
import os

import duckdb
import pandas as pd

from src import config
from src.export_gold import GOLD_TABLES

_WEEKDAYS = {
    1: "Lunes",
    2: "Martes",
    3: "Miércoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sábado",
    7: "Domingo",
}


def open_gold_connection() -> duckdb.DuckDBPyConnection:
    parquet_dir = Path(
        os.environ.get(
            "GOLD_PARQUET_DIR",
            config.RAIZ / "data" / "gold" / "parquet",
        )
    )
    database = config.RAIZ / "data" / "gold" / "observatorio.duckdb"

    if all((parquet_dir / f"{table}.parquet").is_file() for table in GOLD_TABLES):
        connection = duckdb.connect()
        for table in GOLD_TABLES:
            parquet_path = str((parquet_dir / f"{table}.parquet").resolve()).replace("'", "''")
            connection.execute(
                f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{parquet_path}')"
            )
        return connection
    if database.is_file():
        return duckdb.connect(str(database), read_only=True)
    raise FileNotFoundError(
        "No se encontró la capa Oro. Genere data/gold/observatorio.duckdb "
        "o configure GOLD_PARQUET_DIR con los Parquet descargados."
    )


def load_dashboard_frames(connection: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    sales = connection.execute(
        """
        SELECT CAST(d.fecha AS DATE) AS fecha, m.municipio, v.segmento, v.tipo_compra,
               v.energia_kwh, v.valor_cop, v.clientes
        FROM fact_ventas_mensual v
        JOIN dim_fecha d USING (fecha_key)
        JOIN dim_municipio m ON v.municipio_key = m.codigo_municipio
        """
    ).df()
    market = connection.execute(
        """
        SELECT CAST(d.fecha AS DATE) AS fecha, d.mes, d.dia_semana, m.hora,
               m.precio_cop_kwh, m.demanda_kwh, m.volumen_util_pct, m.aportes_mwh,
               d.oni, d.fase_enso
        FROM fact_mercado_horario m
        JOIN dim_fecha d USING (fecha_key)
        """
    ).df()
    hydrology = connection.execute(
        """
        SELECT CAST(d.fecha AS DATE) AS fecha, h.volumen_util_pct,
               h.aportes_mwh, h.oni, h.fase_enso
        FROM fact_hidrologia_diaria h
        JOIN dim_fecha d USING (fecha_key)
        """
    ).df()
    climate = connection.execute(
        """
        SELECT CAST(d.fecha AS DATE) AS fecha, c.municipio, c.precipitacion_mm,
               c.temperatura_media_c
        FROM fact_clima_diario c
        JOIN dim_fecha d USING (fecha_key)
        """
    ).df()
    generation = connection.execute(
        """
        SELECT CAST(d.fecha AS DATE) AS fecha, d.fase_enso, g.categoria_generacion,
               SUM(g.generacion_kwh) AS generacion_kwh
        FROM fact_generacion_recurso g
        JOIN dim_fecha d USING (fecha_key)
        GROUP BY 1, 2, 3
        """
    ).df()
    return {
        "sales": sales,
        "market": market,
        "hydrology": hydrology,
        "climate": climate,
        "generation": generation,
    }


def _date_filter(frame: pd.DataFrame, start_date: date, end_date: date) -> pd.DataFrame:
    dates = pd.to_datetime(frame["fecha"])
    return frame.loc[(dates.dt.date >= start_date) & (dates.dt.date <= end_date)].copy()


def filter_sales(
    frame: pd.DataFrame,
    start_date: date,
    end_date: date,
    municipio: str | None = None,
    segmento: str | None = None,
    tipo_compra: str | None = None,
) -> pd.DataFrame:
    filtered = _date_filter(frame, start_date, end_date)
    for column, value in (
        ("municipio", municipio),
        ("segmento", segmento),
        ("tipo_compra", tipo_compra),
    ):
        if value:
            filtered = filtered.loc[filtered[column] == value]
    return filtered


def filter_market(
    frame: pd.DataFrame,
    start_date: date,
    end_date: date,
    fase_enso: str | None = None,
) -> pd.DataFrame:
    filtered = _date_filter(frame, start_date, end_date)
    if fase_enso:
        filtered = filtered.loc[filtered["fase_enso"] == fase_enso]
    return filtered


def monthly_sales(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["mes", "energia_kwh"])
    result = frame.assign(mes=pd.to_datetime(frame["fecha"]).dt.to_period("M").dt.to_timestamp())
    return result.groupby("mes", as_index=False)["energia_kwh"].sum()


def sales_kpis(frame: pd.DataFrame) -> dict[str, float | int]:
    energy = float(frame["energia_kwh"].sum()) if not frame.empty else 0.0
    value = float(frame["valor_cop"].sum()) if not frame.empty else 0.0
    spot_energy = (
        float(frame.loc[frame["tipo_compra"] == "Bolsa", "energia_kwh"].sum())
        if not frame.empty
        else 0.0
    )
    return {
        "energia_kwh": energy,
        "valor_cop": value,
        "precio_medio_cop_kwh": value / energy if energy else 0.0,
        "participacion_bolsa_pct": 100 * spot_energy / energy if energy else 0.0,
        "municipios": int(frame["municipio"].nunique()) if not frame.empty else 0,
    }


def monthly_climate_price(
    market: pd.DataFrame,
    climate: pd.DataFrame,
) -> pd.DataFrame:
    market_monthly = market.assign(
        mes=pd.to_datetime(market["fecha"]).dt.to_period("M").dt.to_timestamp()
    ).groupby("mes", as_index=False).agg(
        precio_cop_kwh=("precio_cop_kwh", "mean"),
        oni=("oni", "mean"),
        volumen_util_pct=("volumen_util_pct", "mean"),
    )
    rain = climate.dropna(subset=["precipitacion_mm"]).assign(
        mes=pd.to_datetime(climate["fecha"]).dt.to_period("M").dt.to_timestamp()
    ).groupby("mes", as_index=False).agg(
        precipitacion_media_mm=("precipitacion_mm", "mean"),
    )
    return market_monthly.merge(rain, on="mes", how="left").sort_values("mes")


def lag_correlations(monthly: pd.DataFrame, max_lag: int = 6) -> pd.DataFrame:
    """Correlate climate signals in month t with market prices t+lag."""
    rows = []
    ordered = monthly.sort_values("mes").reset_index(drop=True)
    for lag in range(max_lag + 1):
        future_price = ordered["precio_cop_kwh"].shift(-lag)
        rows.append({
            "rezago_meses": lag,
            "correlacion_oni": ordered["oni"].corr(future_price),
            "correlacion_lluvia": ordered["precipitacion_media_mm"].corr(future_price),
            "meses_utilizados": int(future_price.notna().sum()),
        })
    return pd.DataFrame(rows)


def demand_patterns(market: pd.DataFrame) -> dict[str, pd.DataFrame | int]:
    if market.empty:
        empty = pd.DataFrame()
        return {"hour": empty, "weekday": empty, "month": empty, "peak_hour": 0}
    hourly = market.groupby("hora", as_index=False).agg(
        demanda_kwh=("demanda_kwh", "mean"),
        precio_cop_kwh=("precio_cop_kwh", "mean"),
    )
    weekday = market.groupby("dia_semana", as_index=False)["demanda_kwh"].mean()
    weekday["dia"] = weekday["dia_semana"].map(_WEEKDAYS)
    monthly = market.groupby("mes", as_index=False)["demanda_kwh"].mean()
    return {
        "hour": hourly,
        "weekday": weekday,
        "month": monthly,
        "peak_hour": int(hourly.loc[hourly["demanda_kwh"].idxmax(), "hora"]),
    }


def generation_mix(generation: pd.DataFrame) -> pd.DataFrame:
    if generation.empty:
        return pd.DataFrame(columns=["fase_enso", "categoria_generacion", "proporcion_pct"])
    mix = generation.groupby(
        ["fase_enso", "categoria_generacion"], as_index=False
    )["generacion_kwh"].sum()
    totals = mix.groupby("fase_enso")["generacion_kwh"].transform("sum")
    mix["proporcion_pct"] = mix["generacion_kwh"] / totals * 100
    return mix


def business_impact(sales: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    if sales.empty or market.empty:
        return pd.DataFrame()
    contract = sales.loc[sales["tipo_compra"] == "Contrato"].copy()
    contract["mes"] = pd.to_datetime(contract["fecha"]).dt.to_period("M").dt.to_timestamp()
    contracted = contract.groupby("mes", as_index=False).agg(
        energia_contrato_kwh=("energia_kwh", "sum"),
        valor_contrato_cop=("valor_cop", "sum"),
    )
    contracted["precio_contrato_cop_kwh"] = (
        contracted["valor_contrato_cop"] / contracted["energia_contrato_kwh"]
    )
    prices = market.assign(
        mes=pd.to_datetime(market["fecha"]).dt.to_period("M").dt.to_timestamp()
    ).groupby("mes", as_index=False).agg(
        precio_bolsa_cop_kwh=("precio_cop_kwh", "mean"),
    )
    comparison = contracted.merge(prices, on="mes", how="inner")
    comparison["costo_bolsa_estimado_cop"] = (
        comparison["energia_contrato_kwh"] * comparison["precio_bolsa_cop_kwh"]
    )
    comparison["variacion_estimacion_cop"] = (
        comparison["costo_bolsa_estimado_cop"] - comparison["valor_contrato_cop"]
    )
    return comparison


def risk_concentration(sales: pd.DataFrame) -> pd.DataFrame:
    exposed = sales.loc[sales["tipo_compra"] == "Bolsa"]
    if exposed.empty:
        return pd.DataFrame(columns=["municipio", "segmento", "energia_bolsa_kwh"])
    return exposed.groupby(
        ["municipio", "segmento"], as_index=False
    )["energia_kwh"].sum().rename(columns={"energia_kwh": "energia_bolsa_kwh"})


def current_hydrology_periods(hydrology: pd.DataFrame) -> pd.DataFrame:
    periods = (
        ("El Niño 2015–2016", date(2015, 3, 1), date(2016, 5, 31)),
        ("El Niño 2023–2024", date(2023, 5, 1), date(2024, 6, 30)),
        ("Serie disponible 2024–2026", date(2024, 1, 1), date(2026, 9, 30)),
    )
    rows = []
    dates = pd.to_datetime(hydrology["fecha"]).dt.date
    for label, start, end in periods:
        values = hydrology.loc[
            (dates >= start) & (dates <= end), "volumen_util_pct"
        ].dropna()
        rows.append({
            "periodo": label,
            "dias_disponibles": int(values.size),
            "volumen_medio_pct": float(values.mean()) if not values.empty else None,
            "volumen_minimo_pct": float(values.min()) if not values.empty else None,
        })
    return pd.DataFrame(rows)


def own_question_summary(market: pd.DataFrame) -> dict[str, float | int]:
    data = market.dropna(subset=["volumen_util_pct", "precio_cop_kwh"])
    return {
        "correlacion_precio_embalse": float(
            data["precio_cop_kwh"].corr(data["volumen_util_pct"])
        ) if len(data) > 1 else 0.0,
        "observaciones": int(len(data)),
    }
