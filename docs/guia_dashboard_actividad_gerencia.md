# Dashboard de actividad registrada para gerencia

## 1. Dataset

Archivo: [dataset_actividad_gerencia.sql](dataset_actividad_gerencia.sql).
Nombre sugerido en Superset: `actividad_gerencia_v1`.

Es un SELECT independiente: no necesita instalar las vistas analytics anteriores.
No ejecutar el archivo anterior con CREATE VIEW en lugar de este SELECT.
Una fila representa un registro de auditoria, no una hora trabajada ni una
interaccion humana unica. Conserva logs e historial de oportunidades para revision.
`evento_id` identifica una fila; `registro_clave` identifica la entidad afectada.
`usuario_etiqueta` incluye el ID para distinguir cuentas con el mismo nombre.

No se han aplicado exclusiones por nombres, fechas o IDs de la base local.
Los datos locales no describen la produccion. Se requiere validar cobertura alli.

### Guardar en Superset

1. Abrir SQL > SQL Lab / SQL Editor y seleccionar la conexion PostgreSQL de Credi.
2. Ejecutar el SELECT completo del archivo. El usuario de conexion necesita SELECT
   en logs, historial_oportunidades_refinanciacion, usuarios y oficinas.
3. Usar Save > Save dataset o Explore > Save as dataset, segun la version.
   Guardar como `actividad_gerencia_v1`. Guardar solo la consulta no crea el dataset.
4. Abrir Datasets > editar el dataset > Columns. Comprobar que
   `fecha_hora_colombia` es temporal y elegirla como columna temporal predeterminada
   cuando la version muestre esa opcion. Elegirla tambien en cada grafico temporal.
5. Mantener habilitado el filtrado y agrupacion de usuario_etiqueta, entidad,
   actividad, accion, estado_nuevo, oficina_usuario_actual y clasificacion_revision.
6. No incluir LIMIT ni un periodo fijo en el SQL guardado. El limite de previsualizacion
   de SQL Lab no debe confundirse con el total del dataset.

## 2. Alcance de los conteos

Crear dos grupos de graficos dentro del mismo dashboard:

**Actividad atribuida:** filtro fijo `es_asesora = true` y
`clasificacion_revision = 'evento_con_autor'` en TODOS los graficos de ese grupo.
Esto excluye los indicios detectados, pero no certifica que cada registro sea manual.
Revisar que las cuentas seleccionadas representen personas: rol asesora no lo garantiza.
No filtrar usuario_activo_actual para informes historicos, salvo decision explicita.

**Control de cobertura:** sin esos dos filtros fijos. Muestra tambien eventos sin
autor, migraciones detectadas y posibles espejos. No presentar su total como trabajo
de las asesoras. Permite explicar diferencias entre auditoria y actividad atribuida.

La deteccion de migracion solo reconoce observaciones del log que empiezan por
Migrado. No descubre todas las importaciones ni marca automaticamente a sus clientes
o vinculaciones. Una rafaga de eventos requiere investigacion, no una exclusión
automatica por velocidad o por nombre de cuenta.

Los logs cambiar_estado/reabrir_refi de oportunidades se marcan como posibles espejos
del historial. El log agregar_solucion de seguimientos se marca como posible espejo
de la solucion. Validar estas correspondencias en la version de produccion: si falta
el evento alternativo, excluir el log puede omitir una accion real. La consulta conserva
ambos para poder comprobarlo. El historial puede tener efectos secundarios con autor;
un credito creado y una oportunidad convertida no son necesariamente dos tareas humanas.

## 3. Metricas guardadas

En editar dataset > Metrics, crear cada metrica con nombre, etiqueta y expresion SQL.
Las siguientes metricas se interpretan con los filtros fijos de Actividad atribuida.
Usar COUNT DISTINCT para identificar entidades; no sumar IDs ni contar columnas booleanas.

| Nombre | Etiqueta | Expresion SQL |
| --- | --- | --- |
| eventos_registrados | Eventos registrados | `COUNT(DISTINCT evento_id)` |
| registros_afectados | Registros distintos afectados | `COUNT(DISTINCT registro_clave)` |
| usuarios_con_actividad | Cuentas con actividad | `COUNT(DISTINCT usuario_id)` |
| dias_con_registro | Dias con registros | `COUNT(DISTINCT fecha)` |
| clientes_creados | Clientes creados | `COUNT(DISTINCT CASE WHEN entidad = 'pensionados' AND accion = 'crear' THEN registro_clave END)` |
| creditos_creados | Creditos creados | `COUNT(DISTINCT CASE WHEN entidad = 'creditos' AND accion = 'crear' THEN registro_clave END)` |
| seguimientos_creados | Seguimientos creados | `COUNT(DISTINCT CASE WHEN entidad = 'seguimientos' AND accion = 'crear' THEN registro_clave END)` |
| soluciones_registradas | Soluciones registradas | `COUNT(DISTINCT CASE WHEN entidad = 'seguimiento_soluciones' AND accion = 'crear' THEN registro_clave END)` |
| pendientes_resueltos | Pendientes resueltos | `COUNT(DISTINCT CASE WHEN entidad = 'pendientes_credito' AND accion = 'resolver' THEN registro_clave END)` |
| documentos_cargados | Documentos creados | `COUNT(DISTINCT CASE WHEN entidad = 'documentos' AND accion = 'crear' THEN registro_clave END)` |
| reemplazos_documentos | Eventos de reemplazo | `COUNT(DISTINCT CASE WHEN entidad = 'documentos' AND accion = 'reemplazar' THEN evento_id END)` |
| aprobaciones_registradas | Creditos con aprobacion registrada | `COUNT(DISTINCT CASE WHEN entidad = 'creditos' AND accion = 'cambiar_estado' AND estado_nuevo = 'Aprobado' AND estado_anterior IS DISTINCT FROM 'Aprobado' THEN registro_clave END)` |
| oportunidades_convertidas | Oportunidades convertidas | `COUNT(DISTINCT CASE WHEN entidad = 'oportunidades_refinanciacion' AND estado_nuevo = 'convertido' AND estado_anterior IS DISTINCT FROM 'convertido' THEN registro_clave END)` |
| notificaciones_resueltas | Notificaciones resueltas | `COUNT(DISTINCT CASE WHEN entidad = 'notificaciones' AND accion = 'cambiar_estado' AND estado_nuevo = 'resuelta' AND estado_anterior IS DISTINCT FROM 'resuelta' THEN registro_clave END)` |

Una aprobacion se atribuye a quien registro la transicion. No demuestra que esa
persona origino el credito. Una conversion de oportunidad no significa desembolso.
Los seguimientos creados no equivalen a contactos exitosos; tipo_registrado puede
mostrar el canal registrado, pero no certifica que la llamada haya ocurrido.

## 4. Construir los graficos

Desde el dataset elegir Create chart / Explore. Aplicar los filtros fijos indicados,
elegir fecha_hora_colombia, ejecutar y guardar cada grafico en un dashboard llamado
`Credi - Actividad registrada de asesoras`. Los nombres de controles varian por version.

### Fila superior: indicadores

Crear cuatro Big Number (sin tendencia): Eventos registrados, Registros distintos
afectados, Creditos creados, Pendientes resueltos. Usar la metrica correspondiente,
formato entero y los filtros de Actividad atribuida. No aplicar SUM sobre estas metricas.

### Comparacion por persona

- Tipo: Bar Chart, barras horizontales si la version lo permite.
- Dimension: usuario_etiqueta. Metrica: eventos_registrados.
- Orden descendente. Limite de series suficiente para todas las cuentas seleccionadas.
- Titulo: Eventos registrados por cuenta. No titular Productividad o Mejor asesora.

### Evolucion del trabajo

- Tipo: Time-series Line Chart o Time-series Bar Chart.
- Columna temporal: fecha_hora_colombia. Grano: Day.
- Metrica: eventos_registrados. Serie / Group by: usuario_etiqueta.
- Guardar como Actividad diaria. Duplicar con Week y Month para vistas semanales y mensuales.
- El filtro de periodo cambia el rango; no necesariamente cambia el grano de los graficos.
- La columna semana del dataset representa lunes. Comprobar la alineacion semanal
  de la version instalada; usar semana como dimension de tabla si fuera necesario.

### Matriz de resultados registrados

- Tipo: Table, modo Aggregate.
- Dimension: usuario_etiqueta.
- Metricas: clientes_creados, creditos_creados, seguimientos_creados,
  soluciones_registradas, pendientes_resueltos, documentos_cargados,
  reemplazos_documentos, aprobaciones_registradas, oportunidades_convertidas.
- Mostrar enteros. No sumar los distinct de cada persona como total global:
  varias personas pueden actuar sobre un mismo registro.

### Distribucion de acciones

- Tipo: Pivot Table.
- Filas: usuario_etiqueta. Columnas: actividad. Metrica: eventos_registrados.
- Es util para ver si el volumen corresponde a creaciones, correcciones o resoluciones.

### Flujo observado de creditos

- Tipo: Table, modo Aggregate.
- Filtros adicionales: entidad = creditos; accion = cambiar_estado.
- Dimensiones: estado_anterior, estado_nuevo.
- Metrica: eventos_registrados.
- Representa transiciones observadas en el periodo. No es un embudo de conversion
  por cohortes ni el inventario de creditos en cada estado al cierre.

### Detalle auditable

- Tipo: Table, modo Raw records / Raw query.
- Columnas: fecha_hora_colombia, usuario_etiqueta, oficina_usuario_actual,
  entidad, registro_id, accion, estado_anterior, estado_nuevo, fuente, evento_id.
- Orden descendente por fecha_hora_colombia. Paginacion disponible segun version.
- Ajustar el limite de filas y comprobarlo antes de exportar; una tabla truncada
  no es un informe completo. El registro_clave es entidad+ID, no un cliente unico.

### Control de cobertura

- Tipo: Table, modo Aggregate; sin los filtros fijos de Actividad atribuida.
- Dimensiones: clasificacion_revision, fuente, usuario_etiqueta.
- Metrica: eventos_registrados.
- Agregar otro indicador MAX(fecha_hora_colombia), titulado Ultimo evento del periodo.
  No confundirlo con la hora de refresco del dashboard.

## 5. Dashboard y filtros

Editar dashboard, distribuir indicadores arriba, comparacion/tendencia en medio,
matriz/flujo debajo y detalle/control en pestanas separadas si se desea.

En la barra de filtros usar Add/Edit filters:

| Filtro | Tipo / columna | Alcance |
| --- | --- | --- |
| Periodo | Time range | Todos los graficos |
| Asesora/cuenta | Select / usuario_etiqueta | Actividad atribuida, no Control de cobertura |
| Oficina actual | Select / oficina_usuario_actual | Actividad atribuida |
| Entidad | Select / entidad | Distribucion, flujo y detalle |
| Accion | Select / accion | Distribucion, flujo y detalle |

No aplicar Entidad/Accion a los KPI generales: filtrar documentos haria desaparecer
los creditos del total. En Scope comprobar los graficos afectados y explicarlo en
el titulo del bloque. El filtro de cuenta permite escoger personas revisadas por
gerencia, no debe asumir que todas las cuentas con rol asesora son personas.

Guardar y abrir el dashboard fuera del modo edicion. Seleccionar una cuenta y un
rango corto; comprobar que las tablas y los indicadores reaccionan con el alcance
esperado. Los filtros visuales no sustituyen permisos de acceso o RLS.

## 6. Reportes por periodo

Usar limites locales con inicio incluido y fin excluido:

| Reporte | Inicio | Fin |
| --- | --- | --- |
| Dia 14 de octubre de 2026 | 2026-10-14 00:00:00 | 2026-10-15 00:00:00 |
| Semana del 5 al 11 de octubre | 2026-10-05 00:00:00 | 2026-10-12 00:00:00 |
| Septiembre de 2026 | 2026-09-01 00:00:00 | 2026-10-01 00:00:00 |

Revisar la consulta generada del grafico para confirmar >= inicio y < fin.
No convertir por segunda vez fecha_hora_colombia: ya esta expresada en Bogota.
No sumar clientes/registros distintos diarios para obtener distintos mensuales;
recalcular la metrica sobre todo el rango. Un mes parcial debe identificarse como tal.

Exportar la matriz filtrada desde el menu del grafico a CSV. Incluir periodo,
cuentas seleccionadas y reglas de exclusion en la entrega. Esta guia no configura
envio automatico, correos ni informes programados.

## 7. Validar antes de entregar a gerencia

1. Sin filtros, COUNT(*) y COUNT(DISTINCT evento_id) deben coincidir.
2. Elegir una persona y un dia con actividad conocida. Revisar los IDs de origen
   de cinco eventos contra logs o historial y comparar fechas/autores.
3. Comprobar al menos una solucion y un cambio de oportunidad con sus logs espejo.
4. Verificar importaciones en produccion con el equipo; no inferirlas desde local.
5. Comparar el KPI de eventos con el conteo de detalle completo usando los mismos
   filtros. Si el detalle esta limitado, no usar sus filas visibles para conciliar.
6. Verificar eventos cerca de medianoche y la fecha final del rango.

Los dias sin filas significan sin actividad registrada, no ausencia laboral. Una
cuenta sin eventos no aparece en el ranking: mostrar ceros exige calendario y un
listado de personas vigente por periodo. Rol, nombre y oficina son actuales; no
existe historial completo de estas dimensiones en este dataset. No se incluyen
montos historicos, horas trabajadas ni trabajo fuera del sistema.

Referencias oficiales (los controles dependen de la version instalada):
- https://superset.apache.org/user-docs/using-superset/creating-your-first-dashboard/
- https://superset.apache.org/admin-docs/configuration/sql-templating/
