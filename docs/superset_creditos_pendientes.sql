-- Dataset de Superset: creditos pendientes por resolver.
-- Pendiente = cualquier estado distinto de Aprobado, Rechazado o Finalizado:
--   Prospecto, Enviado a cooperativa, Devuelto por corrección, Reenviado, Visado.
-- Una fila por credito. Solo lectura; pegar en SQL Lab y guardar como dataset.
SELECT
    o.nombre                                   AS oficina,
    c.estado                                   AS estado_actual,
    c.id                                       AS credito_id,
    c.nro_libranza,
    p.documento                                AS cedula,
    UPPER(CONCAT_WS(' ',
        NULLIF(TRIM(p.nombre), ''),
        NULLIF(TRIM(p.segundo_nombre), ''),
        NULLIF(NULLIF(TRIM(p.apellidos), ''), 'Sin registrar')
    ))                                         AS pensionado,
    p.celular,
    p.telefono,
    u.nombre                                   AS asesor,
    co.nombre                                  AS cooperativa,
    pg.nombre                                  AS pagaduria,
    c.tipo_credito,
    c.entidad_financiera_origen,
    c.monto_solicitado,
    c.plazo,
    c.valor_cuota,
    (c.fecha_registro AT TIME ZONE 'America/Bogota')::date AS fecha_registro,
    (COALESCE(h.ultimo_cambio, c.fecha_registro) AT TIME ZONE 'America/Bogota')::date
                                               AS fecha_estado_actual,
    (CURRENT_DATE - (COALESCE(h.ultimo_cambio, c.fecha_registro) AT TIME ZONE 'America/Bogota')::date)
                                               AS dias_en_estado,
    COALESCE(pe.pendientes_abiertos, 0)        AS pendientes_abiertos,
    pe.detalle_pendientes,
    c.tiene_documentos_pendientes,
    c.documentos_pendientes,
    c.observaciones
FROM public.creditos c
JOIN public.oficinas     o  ON o.id  = c.oficina_id
JOIN public.pensionados  p  ON p.id  = c.pensionado_id
JOIN public.usuarios     u  ON u.id  = c.asesor_id
JOIN public.cooperativas co ON co.id = c.cooperativa_id
JOIN public.pagadurias   pg ON pg.id = c.pagaduria_id
-- Fecha en que el credito entro a su estado actual
LEFT JOIN LATERAL (
    SELECT MAX(hc.created_at) AS ultimo_cambio
    FROM public.historial_creditos hc
    WHERE hc.credito_id = c.id
      AND hc.estado_nuevo = c.estado
) h ON TRUE
-- Pendientes abiertos (correcciones pedidas por la cooperativa, etc.)
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS pendientes_abiertos,
           STRING_AGG(pc.descripcion, ' | ' ORDER BY pc.created_at) AS detalle_pendientes
    FROM public.pendientes_credito pc
    WHERE pc.credito_id = c.id
      AND pc.estado = 'pendiente'
) pe ON TRUE
WHERE c.is_active = TRUE
  AND c.estado NOT IN ('Aprobado', 'Rechazado', 'Finalizado')
ORDER BY o.nombre, dias_en_estado DESC;
