-- Dataset de actividad operativa. No modifica las tablas del sistema.
-- Una fila por log operativo o evento del historial de oportunidades.
-- Ejecutar con psql -v ON_ERROR_STOP=1. America/Bogota define el dia de negocio.
BEGIN;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE OR REPLACE VIEW analytics.ds_rendimiento_asesoras AS
WITH eventos AS (
    SELECT
        'log:' || l.id AS evento_id,
        'logs'::text AS fuente,
        l.created_at AS ocurrido_en,
        l.usuario_id,
        l.tabla_afectada::text AS entidad,
        l.registro_afectado AS entidad_id,
        l.tipo_accion::text AS accion,
        l.valores_antes ->> 'estado' AS estado_anterior,
        COALESCE(l.valores_despues ->> 'estado', l.valores_despues ->> 'estado_resultante') AS estado_nuevo,
        COALESCE(
            NULLIF(l.valores_despues ->> 'oficina_id', '')::integer,
            NULLIF(l.valores_antes ->> 'oficina_id', '')::integer,
            c.oficina_id, p.oficina_id, s.oficina_id, ss.oficina_id,
            cd.oficina_id, cr.oficina_id, cp.oficina_id, n.oficina_id
        ) AS oficina_entidad_id
    FROM public.logs l
    LEFT JOIN public.creditos c ON l.tabla_afectada = 'creditos' AND c.id = l.registro_afectado
    LEFT JOIN public.pensionados p ON l.tabla_afectada IN ('pensionados', 'pensionado_oficinas') AND p.id = l.registro_afectado
    LEFT JOIN public.seguimientos s ON l.tabla_afectada = 'seguimientos' AND s.id = l.registro_afectado
    LEFT JOIN public.seguimiento_soluciones sol ON l.tabla_afectada = 'seguimiento_soluciones' AND sol.id = l.registro_afectado
    LEFT JOIN public.seguimientos ss ON ss.id = sol.seguimiento_id
    LEFT JOIN public.documentos d ON l.tabla_afectada = 'documentos' AND d.id = l.registro_afectado
    LEFT JOIN public.creditos cd ON cd.id = d.credito_id
    LEFT JOIN public.refinanciaciones r ON l.tabla_afectada = 'refinanciaciones' AND r.id = l.registro_afectado
    LEFT JOIN public.creditos cr ON cr.id = r.credito_id
    LEFT JOIN public.pendientes_credito pe ON l.tabla_afectada = 'pendientes_credito' AND pe.id = l.registro_afectado
    LEFT JOIN public.creditos cp ON cp.id = pe.credito_id
    LEFT JOIN public.notificaciones n ON l.tabla_afectada = 'notificaciones' AND n.id = l.registro_afectado
    WHERE l.tabla_afectada IN (
        'creditos', 'pensionados', 'pensionado_oficinas', 'seguimientos',
        'seguimiento_soluciones', 'documentos', 'refinanciaciones', 'pendientes_credito',
        'notificaciones'
    )
    -- La solucion ya tiene su propio log: agregar_solucion duplica la misma gestion.
    AND NOT (l.tabla_afectada = 'seguimientos' AND l.tipo_accion = 'agregar_solucion')

    UNION ALL

    -- Fuente unica para oportunidades: incluye conversiones que no generan log propio.
    SELECT
        'oportunidad_historial:' || h.id,
        'historial_oportunidades_refinanciacion',
        h.created_at,
        h.usuario_id,
        'oportunidades_refinanciacion',
        h.oportunidad_id,
        CASE WHEN h.estado_anterior IS NULL THEN 'crear' ELSE 'cambiar_estado' END,
        h.estado_anterior,
        h.estado_nuevo,
        op.oficina_id
    FROM public.historial_oportunidades_refinanciacion h
    JOIN public.oportunidades_refinanciacion op ON op.id = h.oportunidad_id
), enriquecidos AS (
    SELECT
        e.*,
        e.ocurrido_en AT TIME ZONE 'America/Bogota' AS fecha_hora_local,
        u.nombre AS asesora_nombre,
        u.rol AS usuario_rol,
        u.is_active AS usuario_activo_actual,
        u.oficina_id AS oficina_usuario_actual_id,
        COALESCE(e.oficina_entidad_id, u.oficina_id) AS oficina_id,
        CASE WHEN e.oficina_entidad_id IS NOT NULL THEN 'entidad_o_log'
             WHEN u.oficina_id IS NOT NULL THEN 'usuario_actual'
             ELSE 'sin_oficina' END AS fuente_oficina,
        CASE WHEN e.usuario_id IS NULL THEN 'sin_usuario_identificado'
             ELSE 'usuario_identificado' END AS origen_actividad,
        CASE e.entidad
            WHEN 'pensionados' THEN 'Clientes'
            WHEN 'pensionado_oficinas' THEN 'Clientes'
            WHEN 'creditos' THEN 'Creditos'
            WHEN 'refinanciaciones' THEN 'Refinanciaciones'
            WHEN 'oportunidades_refinanciacion' THEN 'Oportunidades'
            WHEN 'seguimientos' THEN 'Seguimientos'
            WHEN 'seguimiento_soluciones' THEN 'Seguimientos'
            WHEN 'documentos' THEN 'Documentos'
            WHEN 'pendientes_credito' THEN 'Pendientes'
            WHEN 'notificaciones' THEN 'Notificaciones'
        END AS modulo
    FROM eventos e
    LEFT JOIN public.usuarios u ON u.id = e.usuario_id
)
SELECT
    e.*,
    o.nombre AS oficina_nombre,
    e.fecha_hora_local::date AS fecha,
    date_trunc('week', e.fecha_hora_local)::date AS semana,
    date_trunc('month', e.fecha_hora_local)::date AS mes,
    e.entidad || ':' || e.entidad_id AS entidad_clave,
    (e.usuario_rol = 'asesora') IS TRUE AS es_asesora,
    1 AS eventos,
    CASE WHEN e.usuario_id IS NOT NULL THEN 1 ELSE 0 END AS gestiones_usuario,
    CASE WHEN e.entidad = 'pensionados' AND e.accion = 'crear' THEN 1 ELSE 0 END AS clientes_creados,
    CASE WHEN e.entidad = 'creditos' AND e.accion = 'crear' THEN 1 ELSE 0 END AS creditos_creados,
    CASE WHEN e.entidad = 'creditos' AND e.accion = 'cambiar_estado'
         AND e.estado_nuevo = 'Aprobado' AND e.estado_anterior IS DISTINCT FROM 'Aprobado'
         THEN 1 ELSE 0 END AS eventos_aprobacion,
    CASE WHEN e.entidad = 'refinanciaciones' AND e.accion = 'crear' THEN 1 ELSE 0 END AS refinanciaciones_creadas,
    CASE WHEN e.entidad = 'oportunidades_refinanciacion' AND e.usuario_id IS NOT NULL
         AND e.accion = 'cambiar_estado' AND e.estado_anterior IS DISTINCT FROM e.estado_nuevo
         THEN 1 ELSE 0 END AS gestiones_oportunidades,
    CASE WHEN e.entidad = 'oportunidades_refinanciacion' AND e.estado_nuevo = 'convertido'
         AND e.estado_anterior IS DISTINCT FROM 'convertido' THEN 1 ELSE 0 END AS oportunidades_convertidas,
    CASE WHEN e.entidad = 'oportunidades_refinanciacion' AND e.estado_nuevo = 'aceptado'
         AND e.estado_anterior IS DISTINCT FROM 'aceptado' THEN 1 ELSE 0 END AS eventos_aceptacion,
    CASE WHEN e.entidad = 'seguimientos' AND e.accion = 'crear' THEN 1 ELSE 0 END AS seguimientos_creados,
    CASE WHEN e.entidad = 'seguimiento_soluciones' AND e.accion = 'crear' THEN 1 ELSE 0 END AS soluciones_registradas,
    CASE WHEN e.entidad = 'documentos' AND e.accion = 'crear' THEN 1 ELSE 0 END AS documentos_cargados,
    CASE WHEN e.entidad = 'documentos' AND e.accion = 'reemplazar' THEN 1 ELSE 0 END AS documentos_reemplazados,
    CASE WHEN e.entidad = 'pendientes_credito' AND e.accion = 'crear' THEN 1 ELSE 0 END AS pendientes_creados,
    CASE WHEN e.entidad = 'pendientes_credito' AND e.accion = 'resolver' THEN 1 ELSE 0 END AS pendientes_resueltos,
    e.modulo || ' / ' || e.accion ||
        CASE WHEN e.estado_nuevo IS NOT NULL THEN ' / ' || e.estado_nuevo ELSE '' END AS actividad,
    CASE WHEN e.entidad = 'notificaciones' AND e.accion = 'cambiar_estado'
         AND e.estado_nuevo = 'resuelta' AND e.estado_anterior IS DISTINCT FROM 'resuelta'
         THEN 1 ELSE 0 END AS notificaciones_resueltas,
    CASE WHEN e.entidad = 'notificaciones' AND e.accion = 'asignar' THEN 1 ELSE 0 END AS asignaciones_notificacion,
    CASE WHEN e.entidad = 'creditos' AND e.accion = 'cambiar_estado'
         AND e.estado_nuevo IN ('Enviado a cooperativa', 'Reenviado')
         AND e.estado_anterior IS DISTINCT FROM e.estado_nuevo
         THEN 1 ELSE 0 END AS envios_cooperativa,
    CASE WHEN e.entidad = 'creditos' AND e.accion = 'cambiar_estado'
         AND e.estado_nuevo = 'Devuelto por corrección'
         AND e.estado_anterior IS DISTINCT FROM e.estado_nuevo
         THEN 1 ELSE 0 END AS devoluciones_registradas
FROM enriquecidos e
LEFT JOIN public.oficinas o ON o.id = e.oficina_id;

-- Conceder acceso solo si el rol de BI ya existe.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'superset_reader') THEN
        GRANT USAGE ON SCHEMA analytics TO superset_reader;
        GRANT SELECT ON analytics.ds_rendimiento_asesoras TO superset_reader;
    END IF;
END $$;
COMMIT;
