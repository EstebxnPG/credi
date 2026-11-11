# Rendimiento de asesoras en Credi

Dataset: `analytics.ds_rendimiento_asesoras`.
Dashboard local: http://localhost:8088/superset/dashboard/credi-rendimiento-asesoras/

## Actualizacion del 15 de octubre de 2026

El SQL incluye ahora cambios y asignaciones de notificaciones, estado resultante
de soluciones, etiqueta `actividad`, y contadores de envios a cooperativa y
devoluciones. Docker no estaba disponible durante esta revision: estos cambios
no se han aplicado ni validado contra PostgreSQL. Las cifras de la validacion
inicial al final de este documento corresponden a una version anterior.

Para registrar manualmente el dataset en Superset, aplicar primero el archivo
SQL con el primer comando de Reproducir. En Datasets agregar la conexion Credi,
schema analytics, tabla/vista ds_rendimiento_asesoras. Alternativamente guardar
`SELECT * FROM analytics.ds_rendimiento_asesoras` desde SQL Lab como dataset.
Marcar fecha_hora_local como temporal. No fijar fechas en el SQL del dataset.

### Configuracion gerencial

Filtro habitual: es_asesora = true (rol actual). Filtros del dashboard: periodo,
usuario_id/asesora_nombre, oficina_nombre, modulo, accion, estado_nuevo.
Usar usuario_id junto al nombre para no combinar personas homonimas.

| Visual | Configuracion |
| --- | --- |
| Detalle auditable | Tabla sin agregacion: evento_id, fecha_hora_local, usuario_id, asesora_nombre, oficina_nombre, actividad, entidad_clave, estado_anterior, estado_nuevo, fuente |
| Matriz de trabajo | Filas usuario_id y asesora_nombre; columnas modulo/actividad; COUNT(DISTINCT evento_id) |
| Tendencia | Tiempo fecha_hora_local; grano dia, semana o mes; serie usuario_id; COUNT(DISTINCT evento_id) |
| Resultados registrados | Filas usuario_id y asesora_nombre; SUM de clientes_creados, creditos_creados, seguimientos_creados, soluciones_registradas, pendientes_resueltos, documentos_cargados, documentos_reemplazados, oportunidades_convertidas, notificaciones_resueltas |
| Flujo observado | Filtrar entidad=creditos; filas estado_anterior y estado_nuevo; COUNT(DISTINCT evento_id) |

Metricas adicionales:

```sql
-- Casos distintos tocados, no clientes distintos:
COUNT(DISTINCT entidad_clave)
-- Dias con actividad registrada, no dias de asistencia:
COUNT(DISTINCT fecha)
-- Creditos distintos con aprobacion registrada en el periodo:
COUNT(DISTINCT CASE WHEN eventos_aprobacion = 1 THEN entidad_id END)
```

La suma de eventos mide cambios registrados, no interacciones fisicas ni esfuerzo:
crear un credito puede producir tambien una conversion de oportunidad. Ambos
eventos se conservan en modulos distintos. No sumarlos como dos llamadas o dos
tareas independientes. Un evento sin autor no se asigna a la responsable actual.
Las lecturas de notificaciones no estan incluidas; no equivalen a una gestion.
Este dataset no mide montos historicos aprobados ni saldo pendiente al cierre.
No unir montos actuales de creditos a cada evento para sumarlos: multiplicaria
el dinero por el numero de eventos. Tampoco permite reconstruir un embudo completo
anterior al inicio de la auditoria. Los dias sin eventos no generan filas: para
mostrar ceros hay que combinar calendario y plantilla vigente en cada periodo.

## Reproducir

Desde PowerShell, con los contenedores existentes iniciados:

```powershell
Get-Content -Raw docs/superset_rendimiento_asesoras.sql | docker exec -i credi_db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
Get-Content -Raw scripts/configurar_superset_rendimiento.py | docker exec -i credi_superset python -
```

El segundo comando registra la conexion, el dataset, ocho graficos y el dashboard
mediante la API REST de Superset. Reutiliza sus objetos por nombre; al repetirlo
restablece su configuracion y disposicion. No usar nombres iguales para otros
dashboards. El rol de conexion tiene SELECT solamente sobre esta vista.
Las credenciales se leen del entorno del contenedor y la clave del rol de BI
se genera sin imprimirla; Superset guarda la conexion.

## Que representa una fila

Una actividad registrada en un log operativo o un evento del historial de
oportunidades. `evento_id` identifica la fuente y su ID para evitar colisiones.
`entidad_clave` combina tabla e ID: sirve para contar casos distintos sin mezclar
un credito 10 con un pensionado 10.

La fecha usada por los graficos es `fecha_hora_local`, en America/Bogota.
`fecha`, `semana` (lunes) y `mes` permiten agrupar el mismo dataset.
No se exportan documentos de identidad, telefonos, comentarios ni cargas JSON
completas del log; si se identifican usuarias y oficinas.

## Reglas de conteo

- Los graficos filtran `es_asesora = true`. La autora es `usuario_id` del evento,
  nunca la asesora asignada al credito por defecto.
- Una creacion cuenta cuando la fuente registra la accion `crear`.
- Los logs de oportunidades se excluyen: su historial es la fuente unica e incluye
  conversiones producidas al crear un credito nuevo.
- `seguimientos/agregar_solucion` se excluye porque ya existe el log de creacion
  en `seguimiento_soluciones` para la misma gestion.
- Los eventos sin usuario permanecen disponibles para auditar cobertura. No se
  atribuyen a una asesora. No todo evento sin usuario demuestra automatizacion:
  algunas rutas de reapertura tambien omiten el autor.
- No se filtra por `is_active` de las entidades: una baja no borra trabajo pasado.
- Una conversion significa credito nuevo creado, no aprobacion ni desembolso.
- `eventos_aprobacion` cuenta transiciones: una reaprobacion puede sumar otro
  evento del mismo credito. Para creditos distintos aprobados, usar
  `COUNT(DISTINCT CASE WHEN eventos_aprobacion = 1 THEN entidad_id END)`.
- Las gestiones no equivalen a horas trabajadas ni representan todo el trabajo
  fuera del sistema. Tampoco se propone una puntuacion de productividad.

## Oficina y limites historicos

Se prioriza oficina incluida en el log; despues la oficina de la entidad;
finalmente la oficina actual del usuario. `fuente_oficina` expone esta procedencia.
La oficina de la entidad y el rol del usuario pueden haber cambiado: no existe
una copia historica completa de esas dimensiones para todos los eventos.
Por eso el ranking por oficina/rol historicos puede variar tras una reasignacion.
`oficina_usuario_actual_id` permite distinguir la afiliacion actual de la oficina
del caso. No unir pensionados con todas sus oficinas vinculadas: multiplicaria filas.

Los logs no garantizan cobertura de cargas por SQL, importaciones ni operaciones
anteriores a la instrumentacion. La vista mide actividad registrada, no inventa
autoras para los registros antiguos. Los catalogos administrativos no forman
parte del rendimiento de asesoras. Esta vista no reconstruye pendientes al
cierre de cada fecha; eso requiere un modelo historico separado.

## Dashboard y entrega de informes

Incluye tres indicadores (gestiones, creditos creados, conversiones), actividad
por asesora y modulo, tendencia diaria, tabla de resultados, estados de
oportunidades y casos distintos trabajados. Todos usan la misma vista.

Filtros: Periodo, Oficina, Asesora y Modulo. El filtro de modulo tambien afecta
los indicadores: por ejemplo, al seleccionar Documentos, creditos creados sera 0.

Para informes cerrados, seleccionar en Periodo un rango personalizado con inicio
incluido y fin excluido:

| Informe | Inicio | Fin |
| --- | --- | --- |
| Diario del 7 de septiembre de 2026 | 2026-09-07 00:00:00 | 2026-09-08 00:00:00 |
| Semanal del 31 de agosto al 6 de septiembre | 2026-08-31 00:00:00 | 2026-09-07 00:00:00 |
| Mensual de agosto de 2026 | 2026-08-01 00:00:00 | 2026-09-01 00:00:00 |

Aplicar el rango y exportar la tabla de resultados como CSV desde el menu del
grafico. El informe debe indicar periodo, filtros y ultima fecha disponible.
Un periodo en curso debe presentarse como parcial, no compararse directamente
con otro cerrado. Los conteos distintos semanales/mensuales se calculan sobre
todo el rango: no sumar los distintos de cada dia.

La vista se consulta en vivo; no necesita un ETL para este alcance. Refrescar
los graficos para recoger nuevas operaciones. No se ha configurado envio
automatico de informes por correo.

## Validacion inicial

Vista aplicada a PostgreSQL local: 7.842 filas, 7.842 IDs unicos, 3.105 eventos
de usuarias con rol actual asesora y cero filas sin oficina. Datos disponibles
del 20 de marzo al 7 de septiembre de 2026. No representan actividad de octubre.
Las consultas de los ocho graficos se comprobaron mediante `/api/v1/chart/data`
con resultado `success`. La revision visual requiere una sesion web iniciada.

Comprobacion reproducible:

```sql
SELECT count(*) AS eventos,
       count(DISTINCT evento_id) AS ids_unicos,
       min(fecha) AS desde, max(fecha) AS hasta,
       count(*) FILTER (WHERE es_asesora) AS eventos_asesoras,
       count(*) FILTER (WHERE oficina_id IS NULL) AS sin_oficina
FROM analytics.ds_rendimiento_asesoras;
```

Referencia de la integracion: https://superset.apache.org/docs/api/
