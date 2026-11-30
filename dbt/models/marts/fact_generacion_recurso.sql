select
    cast(strftime(g.fecha, '%Y%m%d') as integer) as fecha_key,
    g.hora,
    g.codigo_recurso as recurso_key,
    g.generacion_kwh,
    case
        when lower(coalesce(r.fuente_energia, '')) like '%agua%'
          or lower(coalesce(r.fuente_energia, '')) like '%hidro%' then 'Hidráulica'
        when lower(coalesce(r.fuente_energia, '')) like '%solar%' then 'Solar'
        when lower(coalesce(r.fuente_energia, '')) like '%viento%'
          or lower(coalesce(r.fuente_energia, '')) like '%eol%' then 'Eólica'
        when lower(coalesce(r.fuente_energia, '')) like '%gas%'
          or lower(coalesce(r.fuente_energia, '')) like '%carbon%'
          or lower(coalesce(r.fuente_energia, '')) like '%carbón%'
          or lower(coalesce(r.fuente_energia, '')) like '%acpm%'
          or lower(coalesce(r.fuente_energia, '')) like '%combust%'
          or lower(coalesce(r.fuente_energia, '')) like '%jet%'
          or lower(coalesce(r.fuente_energia, '')) like '%glp%' then 'Térmica'
        else 'Otras'
    end as categoria_generacion
from {{ ref('stg_xm_generacion_recurso_horario') }} g
inner join {{ ref('dim_recurso') }} r on r.codigo_recurso = g.codigo_recurso
