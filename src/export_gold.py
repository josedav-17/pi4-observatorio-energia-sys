from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

from src import config

GOLD_TABLES = (
    "dim_fecha",
    "dim_municipio",
    "dim_recurso",
    "dim_estacion",
    "dim_enso",
    "fact_ventas_mensual",
    "fact_mercado_horario",
    "fact_hidrologia_diaria",
    "fact_generacion_recurso",
    "fact_clima_diario",
)


def export_gold_parquet(
    database: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> list[Path]:
    """Export the dbt marts and dimensions as one Parquet file per table."""
    database = Path(database) if database else config.RAIZ / "data" / "gold" / "observatorio.duckdb"
    output_dir = Path(output_dir) if output_dir else config.RAIZ / "data" / "gold" / "parquet"

    if not database.is_file():
        raise FileNotFoundError(f"No existe la base Oro: {database}")
    output_dir.mkdir(parents=True, exist_ok=True)

    exported = []
    with duckdb.connect(str(database), read_only=True) as connection:
        available = {
            row[0] for row in connection.execute("SHOW TABLES").fetchall()
        }
        missing = sorted(set(GOLD_TABLES) - available)
        if missing:
            raise RuntimeError(f"Faltan tablas de Oro en {database}: {', '.join(missing)}")

        for table in GOLD_TABLES:
            destination = (output_dir / f"{table}.parquet").resolve()
            quoted_path = str(destination).replace("'", "''")
            connection.execute(
                f"COPY (SELECT * FROM {table}) TO '{quoted_path}' (FORMAT PARQUET)"
            )
            exported.append(destination)

    return exported


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporta las tablas dimensionales Oro a Parquet.")
    parser.add_argument("--database", type=Path, help="Ruta a observatorio.duckdb.")
    parser.add_argument("--output-dir", type=Path, help="Directorio de salida Parquet.")
    args = parser.parse_args()

    for path in export_gold_parquet(args.database, args.output_dir):
        print(f"Exportado: {path}")


if __name__ == "__main__":
    main()
