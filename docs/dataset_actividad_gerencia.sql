-- SELECT para SQL Lab: guardar como actividad_gerencia_v1.
-- No crea vistas ni modifica datos. Una fila por registro de auditoria.
-- Los filtros de periodo y usuario se aplican desde Superset.
WITH eventos AS (
    SELECT
        'log:' || l.id AS evento_id,
        'logs' AS fuente,
        l.created_at AS fecha_evento,
        l.usuario_id,
        l.tabla_afectada AS entidad,
        l.registro_afectado AS registro_id,
        l.tipo_accion AS accion,
        l.valores_antes ->> 'estado' AS estado_anterior,
        COALESCE(l.valores_despues ->> 'estado',
                 l.valores_despues ->> 'estado_resultante') AS estado_nuevo,
        l.valores_despues ->> 'tipo' AS tipo_registrado,
        COALESCE(l.valores_despues ->> 'observaciones', '')
            ILIKE 'Migrado%' AS indicio_migracion,
        (l.tabla_afectada = 'seguimientos'
         AND l.tipo_accion = 'agregar_solucion')
        OR (l.tabla_afectada = 'oportunidades_refinanciacion'
            AND l.tipo_accion IN ('cambiar_estado', 'reabrir_refi'))
            AS posible_evento_espejo
    FROM public.logs l

    UNION ALL

    SELECT
        'oportunidad_historial:' || h.id,
        'historial_oportunidades_refinanciacion',
        h.created_at,
        h.usuario_id,
        'oportunidades_refinanciacion',
        h.oportunidad_id,
        CASE WHEN h.estado_anterior IS NULL
             THEN 'crear' ELSE 'cambiar_estado' END,
        h.estado_anterior,
        h.estado_nuevo,
        NULL::text,
        FALSE,
        FALSE
    FROM public.historial_oportunidades_refinanciacion h
)
SELECT
    e.*,
    e.fecha_evento AT TIME ZONE 'America/Bogota' AS fecha_hora_colombia,
    (e.fecha_evento AT TIME ZONE 'America/Bogota')::date AS fecha,
    date_trunc('week', e.fecha_evento AT TIME ZONE 'America/Bogota')::date AS semana,
    date_trunc('month', e.fecha_evento AT TIME ZONE 'America/Bogota')::date AS mes,
    u.nombre AS usuario_nombre,
    CASE WHEN e.usuario_id IS NULL THEN 'Sin autor identificado'
         ELSE COALESCE(u.nombre, 'Usuario no encontrado') || ' [ID ' || e.usuario_id || ']'
    END AS usuario_etiqueta,
    u.rol AS rol_actual,
    u.is_active AS usuario_activo_actual,
    o.nombre AS oficina_usuario_actual,
    e.entidad || ':' || e.registro_id AS registro_clave,
    e.entidad || ' / ' || e.accion AS actividad,
    (u.rol = 'asesora') IS TRUE AS es_asesora,
    CASE
        WHEN e.usuario_id IS NULL THEN 'sin_autor_identificado'
        WHEN u.id IS NULL THEN 'usuario_no_encontrado'
        WHEN e.indicio_migracion THEN 'posible_migracion'
        WHEN e.posible_evento_espejo THEN 'posible_duplicado_entre_fuentes'
        ELSE 'evento_con_autor'
    END AS clasificacion_revision
FROM eventos e
LEFT JOIN public.usuarios u ON u.id = e.usuario_id
LEFT JOIN public.oficinas o ON o.id = u.oficina_id
