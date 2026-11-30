import duckdb
import pandas as pd

from src.export_gold import GOLD_TABLES, export_gold_parquet


def test_exporta_un_parquet_por_cada_tabla_oro(tmp_path):
    database = tmp_path / "gold.duckdb"
    output = tmp_path / "parquet"
    with duckdb.connect(str(database)) as connection:
        for table in GOLD_TABLES:
            connection.register("sample", pd.DataFrame({"value": [table]}))
            connection.execute(f"CREATE TABLE {table} AS SELECT * FROM sample")
            connection.unregister("sample")

    exported = export_gold_parquet(database, output)

    assert {path.name for path in exported} == {f"{table}.parquet" for table in GOLD_TABLES}
    assert all(path.is_file() for path in exported)
    with duckdb.connect() as connection:
        value = connection.execute(
            "SELECT value FROM read_parquet(?)",
            [str(output / "fact_ventas_mensual.parquet")],
        ).fetchone()
    assert value == ("fact_ventas_mensual",)


def test_exportacion_falla_si_no_existe_una_tabla_oro(tmp_path):
    database = tmp_path / "gold.duckdb"
    duckdb.connect(str(database)).close()

    try:
        export_gold_parquet(database, tmp_path / "parquet")
    except RuntimeError as error:
        assert "Faltan tablas de Oro" in str(error)
    else:
        raise AssertionError("La exportación debe reportar las tablas faltantes")
