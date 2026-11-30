select
    cast(strftime(e.fecha, '%Y%m%d') as integer) as fecha_key,
    e.volumen_util_pct,
    a.aportes_mwh,
    n.oni,
    n.fase_enso
from {{ ref('stg_xm_embalses_diario') }} e
left join {{ ref('stg_xm_aportes_hidricos_diario') }} a on e.fecha = a.fecha
left join {{ ref('stg_noaa_oni_mensual') }} n
    on date_trunc('month', e.fecha) = date_trunc('month', n.fecha)
