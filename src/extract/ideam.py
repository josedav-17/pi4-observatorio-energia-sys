from __future__ import annotations

from datetime import date

import pandas as pd

from src import config
from src.utils import guardar_bronce, http_json, log, ventanas, ya_existe

NOMBRE = "ideam_precipitacion_diaria"
CAMPOS = "codigoestacion, nombreestacion, departamento, municipio, latitud, longitud"
PAGINA = 50000


def consulta_soql(inicio: date, fin: date, offset: int) -> dict[str, str | int]:
    return {
        "$select": (
            f"{CAMPOS}, date_trunc_ymd(fechaobservacion) AS fecha, "
            "sum(valorobservado) AS precipitacion_mm"
        ),
        "$where": (
            f"departamento = '{config.IDEAM_DEPARTAMENTO}' AND "
            "descripcionsensor like '%PRECIPITACIÓN%' AND "
            f"fechaobservacion BETWEEN '{inicio}T00:00:00' AND '{fin}T23:59:59'"
        ),
        "$group": f"{CAMPOS}, fecha",
        "$order": "fecha, codigoestacion",
        "$limit": PAGINA,
        "$offset": offset,
    }


def extraer(forzar: bool = False) -> None:
    log("IDEAM - precipitación diaria (SoQL)")
    if ya_existe(NOMBRE, forzar):
        return

    filas = []
    for inicio, fin in ventanas(
        config.IDEAM_FECHA_INICIO, config.FECHA_FIN, config.IDEAM_DIAS_VENTANA
    ):
        offset = 0
        filas_ventana = 0
        while True:
            lote = http_json(
                "GET",
                config.IDEAM_URL,
                params=consulta_soql(inicio, fin, offset),
            )
            filas.extend(lote)
            filas_ventana += len(lote)
            if len(lote) < PAGINA:
                break
            offset += PAGINA
        log(f"   semana {inicio} a {fin}: {filas_ventana} filas")

    guardar_bronce(
        pd.DataFrame(filas),
        NOMBRE,
        fuente="IDEAM",
        origen=config.IDEAM_URL,
    )


if __name__ == "__main__":
    import sys

    extraer(forzar="--forzar" in sys.argv)
