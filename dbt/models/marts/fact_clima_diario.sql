with precipitacion as (
    select fecha, codigo_estacion, municipio, precipitacion_mm
    from {{ ref('stg_ideam_precipitacion_diaria') }}
),
temperatura as (
    select fecha, codigo_estacion, temperatura_media_c, temperatura_minima_c, temperatura_maxima_c
    from {{ ref('stg_ideam_temperatura_diaria') }}
),
clima as (
    select
        coalesce(p.fecha, t.fecha) as fecha,
        coalesce(p.codigo_estacion, t.codigo_estacion) as codigo_estacion,
        p.municipio,
        p.precipitacion_mm,
        t.temperatura_media_c,
        t.temperatura_minima_c,
        t.temperatura_maxima_c
    from precipitacion p
    full outer join temperatura t
        on p.fecha = t.fecha and p.codigo_estacion = t.codigo_estacion
)
select
    cast(strftime(c.fecha, '%Y%m%d') as integer) as fecha_key,
    c.codigo_estacion as estacion_key,
    e.codigo_municipio,
    coalesce(c.municipio, e.municipio) as municipio,
    c.precipitacion_mm,
    c.temperatura_media_c,
    c.temperatura_minima_c,
    c.temperatura_maxima_c
from clima c
join {{ ref('dim_estacion') }} e on c.codigo_estacion = e.codigo_estacion
join {{ ref('dim_fecha') }} f on cast(strftime(c.fecha, '%Y%m%d') as integer) = f.fecha_key
