from datetime import date

from src.extract.ideam import consulta_soql


def test_consulta_ideam_filtra_precipitacion_de_antioquia_por_dia():
    query = consulta_soql(date(2026, 1, 1), date(2026, 1, 7), 50000)

    assert "sum(valorobservado) AS precipitacion_mm" in query["$select"]
    assert "departamento = 'ANTIOQUIA'" in query["$where"]
    assert "descripcionsensor like '%PRECIPITACIÓN%'" in query["$where"]
    assert "2026-01-01T00:00:00" in query["$where"]
    assert query["$limit"] == 50000
    assert query["$offset"] == 50000
