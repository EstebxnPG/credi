"""Ejecutar dentro de credi_superset. Credenciales por entorno; nunca se imprimen.

Usa la API REST de Superset para registrar el dataset y un dashboard operativo.
Reutiliza objetos por nombre. No modifica dashboards ajenos.
"""
import json
import os
import secrets
from urllib.parse import quote

import psycopg2
from psycopg2 import sql
import requests


BASE = 'http://localhost:8088/api/v1'
DATABASE = 'Credi - Rendimiento operativo'
TABLE = 'ds_rendimiento_asesoras'
TITLE = 'Credi - Rendimiento de asesoras'
s = requests.Session()


def api(method, path, **kwargs):
    response = s.request(method, BASE + path, timeout=90, **kwargs)
    if not response.ok:
        # No exponer URIs de conexion ni tokens en errores de la API.
        raise RuntimeError(f'{method} {path}: HTTP {response.status_code}')
    return response.json()


def listed(path):
    return api('GET', path, params={'q': '(page_size:100)'})['result']


token = api('POST', '/security/login', json={
    'username': os.environ['SUPERSET_ADMIN_USERNAME'],
    'password': os.environ['SUPERSET_ADMIN_PASSWORD'],
    'provider': 'db', 'refresh': True,
})['access_token']
s.headers['Authorization'] = 'Bearer ' + token
s.headers['X-CSRFToken'] = api('GET', '/security/csrf_token/')['result']
s.headers['Referer'] = 'http://localhost:8088/'

database = next((d for d in listed('/database/') if d['database_name'] == DATABASE), None)
if database:
    database_id = database['id']
else:
    password = secrets.token_urlsafe(36)
    role = 'superset_rendimiento_reader'
    with psycopg2.connect(host='db', dbname=os.environ['POSTGRES_DB'],
                          user=os.environ['POSTGRES_USER'],
                          password=os.environ['POSTGRES_PASSWORD']) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (role,))
            if cur.fetchone():
                raise RuntimeError('El rol de BI ya existe sin conexion registrada; revisar antes de cambiar sus credenciales.')
            cur.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD %s').format(sql.Identifier(role)), (password,))
            cur.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(
                sql.Identifier(os.environ['POSTGRES_DB']), sql.Identifier(role)))
            cur.execute(sql.SQL('GRANT USAGE ON SCHEMA analytics TO {}').format(sql.Identifier(role)))
            cur.execute(sql.SQL('GRANT SELECT ON analytics.ds_rendimiento_asesoras TO {}').format(sql.Identifier(role)))
    uri = f'postgresql+psycopg2://{role}:{quote(password, safe="")}@db:5432/{quote(os.environ["POSTGRES_DB"], safe="")}'
    database_id = api('POST', '/database/', json={
        'database_name': DATABASE, 'sqlalchemy_uri': uri,
        'expose_in_sqllab': True, 'allow_dml': False,
        'allow_ctas': False, 'allow_cvas': False,
    })['id']

dataset = next((d for d in listed('/dataset/')
                if d['table_name'] == TABLE and d['database']['id'] == database_id), None)
dataset_id = dataset['id'] if dataset else api('POST', '/dataset/', json={
    'database': database_id, 'schema': 'analytics', 'table_name': TABLE,
})['id']
api('PUT', f'/dataset/{dataset_id}', json={
    'main_dttm_col': 'fecha_hora_local',
    'description': 'Actividad operativa registrada. Una fila por evento; America/Bogota. '
                   'Filtrar es_asesora=true para rendimiento. Rol y oficina pueden reflejar su valor actual. '
                   'No mide tiempo trabajado ni actividad que no haya sido registrada.',
})
with psycopg2.connect(host='db', dbname=os.environ['POSTGRES_DB'],
                      user=os.environ['POSTGRES_USER'],
                      password=os.environ['POSTGRES_PASSWORD']) as conn:
    with conn.cursor() as cur:
        cur.execute('SELECT min(fecha), max(fecha) FROM analytics.ds_rendimiento_asesoras')
        first_date, last_date = cur.fetchone()


def metric(column, label):
    return {'expressionType': 'SQL', 'sqlExpression': f'SUM({column})',
            'label': label, 'optionName': 'metric_' + column}


def distinct(expression, label):
    return {'expressionType': 'SQL', 'sqlExpression': f'COUNT(DISTINCT {expression})',
            'label': label, 'optionName': 'distinct_' + label}


filters = [{'expressionType': 'SIMPLE', 'subject': 'es_asesora',
            'operator': '==', 'comparator': True, 'clause': 'WHERE',
            'sqlExpression': None, 'filterOptionName': 'solo_asesoras'}]
dashboard = next((d for d in listed('/dashboard/') if d['dashboard_title'] == TITLE), None)
dashboard_id = dashboard['id'] if dashboard else api('POST', '/dashboard/', json={
    'dashboard_title': TITLE, 'slug': 'credi-rendimiento-asesoras', 'published': True,
})['id']

charts = [
    ('Gestiones registradas', 'big_number_total', {'metric': metric('gestiones_usuario', 'Gestiones')}),
    ('Creditos creados', 'big_number_total', {'metric': metric('creditos_creados', 'Creditos creados')}),
    ('Oportunidades convertidas', 'big_number_total', {'metric': metric('oportunidades_convertidas', 'Conversiones')}),
    ('Actividad por asesora y modulo', 'dist_bar', {
        'metrics': [metric('gestiones_usuario', 'Gestiones')],
        'groupby': ['asesora_nombre'], 'columns': ['modulo'],
        'stacked': True, 'bar_stacked': True, 'order_desc': True,
    }),
    ('Actividad diaria', 'echarts_timeseries_bar', {
        'metrics': [metric('gestiones_usuario', 'Gestiones')],
        'groupby': ['asesora_nombre'], 'x_axis': 'fecha_hora_local',
        'time_grain_sqla': 'P1D', 'stack': True,
    }),
    ('Resultados por asesora', 'table', {
        'groupby': ['oficina_nombre', 'asesora_nombre'],
        'metrics': [metric(c, label) for c, label in [
            ('clientes_creados', 'Clientes creados'), ('creditos_creados', 'Creditos creados'),
            ('eventos_aprobacion', 'Eventos de aprobacion'),
            ('refinanciaciones_creadas', 'Refinanciaciones creadas'),
            ('gestiones_oportunidades', 'Gestiones de oportunidades'),
            ('oportunidades_convertidas', 'Conversiones'),
            ('seguimientos_creados', 'Seguimientos creados'),
            ('soluciones_registradas', 'Soluciones'),
            ('documentos_cargados', 'Documentos cargados'),
            ('documentos_reemplazados', 'Documentos reemplazados'),
            ('pendientes_resueltos', 'Pendientes resueltos'),
        ]], 'include_time': False,
    }),
    ('Oportunidades gestionadas por estado', 'dist_bar', {
        'groupby': ['asesora_nombre'], 'columns': ['estado_nuevo'],
        'metrics': [metric('gestiones_oportunidades', 'Gestiones')],
        'adhoc_filters': filters + [{'expressionType': 'SIMPLE', 'subject': 'entidad',
            'operator': '==', 'comparator': 'oportunidades_refinanciacion',
            'clause': 'WHERE', 'filterOptionName': 'oportunidades'}],
        'bar_stacked': True,
    }),
    ('Casos distintos trabajados', 'table', {
        'groupby': ['oficina_nombre', 'asesora_nombre', 'modulo'],
        'metrics': [distinct('entidad_clave', 'Casos distintos'), metric('gestiones_usuario', 'Gestiones')],
    }),
]
existing = listed('/chart/')
chart_ids = []
for name, viz, options in charts:
    name = 'Credi | ' + name
    params = {'datasource': f'{dataset_id}__table', 'viz_type': viz,
              'adhoc_filters': filters, 'time_range': 'No filter',
              'granularity_sqla': 'fecha_hora_local', 'row_limit': 10000,
              'show_legend': True, **options}
    body = {'slice_name': name, 'viz_type': viz, 'datasource_id': dataset_id,
            'datasource_type': 'table', 'params': json.dumps(params),
            'dashboards': [dashboard_id]}
    found = next((c for c in existing if c['slice_name'] == name), None)
    if found:
        api('PUT', f'/chart/{found["id"]}', json=body)
        chart_id = found['id']
    else:
        chart_id = api('POST', '/chart/', json=body)['id']
    chart_ids.append(chart_id)

position = {
    'DASHBOARD_VERSION_KEY': 'v2',
    'ROOT_ID': {'id': 'ROOT_ID', 'type': 'ROOT', 'children': ['GRID_ID']},
    'GRID_ID': {'id': 'GRID_ID', 'type': 'GRID', 'children': [], 'parents': ['ROOT_ID']},
}
# Una nota visible evita presentar datos locales antiguos como actividad actual.
position['GRID_ID']['children'].append('ROW-NOTE')
position['ROW-NOTE'] = {'id': 'ROW-NOTE', 'type': 'ROW', 'children': ['NOTE'],
                        'parents': ['ROOT_ID', 'GRID_ID'], 'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
position['NOTE'] = {'id': 'NOTE', 'type': 'MARKDOWN', 'children': [],
                   'parents': ['ROOT_ID', 'GRID_ID', 'ROW-NOTE'], 'meta': {
                       'width': 12, 'height': 90,
                       'code': '### Rendimiento de asesoras\nFiltra por periodo, oficina y asesora. Zona horaria: America/Bogota. '
                               f'**Datos disponibles: {first_date} a {last_date}.** '
                               'El estado convertido significa nuevo credito creado; no desembolso. '
                               'La actividad disponible depende de la ultima fecha registrada en el dataset. '
                               'Rol y oficina consultados del estado actual cuando el evento no conserva esos datos.',
                   }}
for row_no, indices in enumerate([[0, 1, 2], [3, 4], [5], [6, 7]]):
    row_id = f'ROW-{row_no}'
    position['GRID_ID']['children'].append(row_id)
    position[row_id] = {'id': row_id, 'type': 'ROW', 'children': [],
                       'parents': ['ROOT_ID', 'GRID_ID'], 'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
    for index in indices:
        key = f'CHART-{chart_ids[index]}'
        position[row_id]['children'].append(key)
        position[key] = {'id': key, 'type': 'CHART', 'children': [],
                         'parents': ['ROOT_ID', 'GRID_ID', row_id],
                         'meta': {'chartId': chart_ids[index], 'width': 12 // len(indices),
                                  'height': 22 if row_no == 0 else 65,
                                  'sliceName': 'Credi | ' + charts[index][0]}}

native = []
for name, column in [('Oficina', 'oficina_nombre'), ('Asesora', 'asesora_nombre'), ('Modulo', 'modulo')]:
    native.append({'id': 'FILTER-' + column, 'name': name, 'filterType': 'filter_select',
                   'targets': [{'datasetId': dataset_id, 'column': {'name': column}}],
                   'defaultDataMask': {'extraFormData': {}, 'filterState': {}},
                   'cascadeParentIds': [], 'scope': {'rootPath': ['ROOT_ID'], 'excluded': []},
                   'controlValues': {'enableEmptyFilter': False, 'multiSelect': True,
                                     'searchAllOptions': True}})
native.insert(0, {'id': 'FILTER-periodo', 'name': 'Periodo', 'filterType': 'filter_time',
                  'targets': [{}], 'defaultDataMask': {'extraFormData': {'time_range': 'No filter'},
                                                      'filterState': {'value': 'No filter'}},
                  'cascadeParentIds': [], 'scope': {'rootPath': ['ROOT_ID'], 'excluded': []},
                  'controlValues': {}})
api('PUT', f'/dashboard/{dashboard_id}', json={
    'position_json': json.dumps(position),
    'json_metadata': json.dumps({'native_filter_configuration': native}),
})
print(json.dumps({'dataset_id': dataset_id, 'dashboard_id': dashboard_id,
                  'chart_ids': chart_ids,
                  'url': 'http://localhost:8088/superset/dashboard/credi-rendimiento-asesoras/'}))
