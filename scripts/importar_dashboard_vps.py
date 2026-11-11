"""Importa el dashboard usando un dataset YA existente en el Superset destino.

Ejecutar con el Python del contenedor de Superset. No requiere claves nuevas.
Probado con Superset 4.1.1; usa el importador interno de esa familia de versiones.
"""
import argparse
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import yaml


def replace_uuid(value, old, new):
    if isinstance(value, dict):
        return {k: replace_uuid(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [replace_uuid(v, old, new) for v in value]
    if isinstance(value, str):
        return value.replace(old, new)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--listar', action='store_true', help='Solo lista los datasets disponibles')
    parser.add_argument('--dataset', type=int, help='ID del dataset existente en el VPS')
    parser.add_argument('--usuario', default='admin', help='Usuario administrador existente en Superset')
    parser.add_argument('--zip', default=str(Path(__file__).with_name('credi_rendimiento_dashboard.zip')))
    parser.add_argument('--validar', action='store_true', help='Valida sin importar')
    args = parser.parse_args()

    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset import db, security_manager
        from superset.connectors.sqla.models import SqlaTable

        if args.listar:
            for dataset in db.session.query(SqlaTable).order_by(SqlaTable.id):
                print(f'ID={dataset.id} | {dataset.table_name} | schema={dataset.schema} | '
                      f'conexion={dataset.database.database_name}')
            return
        if args.dataset is None:
            parser.error('Indica --dataset ID o usa --listar primero.')

        dataset = db.session.query(SqlaTable).filter_by(id=args.dataset).one_or_none()
        if dataset is None:
            raise SystemExit('No existe ese ID de dataset. Usa --listar.')
        user = security_manager.find_user(username=args.usuario)
        if user is None or not any(role.name == 'Admin' for role in user.roles):
            raise SystemExit('Indica con --usuario un administrador existente de Superset.')

        # Validar que el dataset pegado en el servidor tiene las columnas necesarias.
        required = {
            'fecha_hora_local', 'es_asesora', 'asesora_nombre', 'oficina_nombre',
            'modulo', 'entidad', 'estado_nuevo', 'entidad_clave', 'gestiones_usuario',
            'clientes_creados', 'creditos_creados', 'eventos_aprobacion',
            'refinanciaciones_creadas', 'gestiones_oportunidades',
            'oportunidades_convertidas', 'seguimientos_creados', 'soluciones_registradas',
            'documentos_cargados', 'documentos_reemplazados', 'pendientes_resueltos',
        }
        missing = required - {c.column_name for c in dataset.columns}
        if missing:
            raise SystemExit('El dataset elegido no tiene estas columnas: ' + ', '.join(sorted(missing))
                             + '. Revisa el dataset o sincroniza sus columnas antes de importar.')

        configs = {}
        with ZipFile(args.zip) as archive:
            for name in archive.namelist():
                parts = PurePosixPath(name).parts
                if name.endswith('.yaml') and len(parts) > 1:
                    configs['/'.join(parts[1:])] = yaml.safe_load(archive.read(name))
        sources = [(p, c) for p, c in configs.items() if p.startswith('datasets/')]
        if len(sources) != 1:
            raise SystemExit('El ZIP debe contener exactamente el dataset del dashboard de Credi.')
        source_path, source = sources[0]
        if source.get('table_name') != 'ds_rendimiento_asesoras':
            raise SystemExit('El ZIP no corresponde al dashboard de rendimiento de Credi.')

        old_uuid, target_uuid = str(source['uuid']), str(dataset.uuid)
        configs = {p: replace_uuid(c, old_uuid, target_uuid) for p, c in configs.items()}
        # Cambiar identidad y conexion; el importador conserva los objetos ya existentes.
        configs[source_path]['database_uuid'] = str(dataset.database.uuid)
        configs[source_path]['table_name'] = dataset.table_name
        configs[source_path]['schema'] = dataset.schema
        configs[source_path]['sql'] = dataset.sql
        for path, config in configs.items():
            if path.startswith('databases/'):
                config['uuid'] = str(dataset.database.uuid)
                config['database_name'] = dataset.database.database_name
                config['sqlalchemy_uri'] = dataset.database.sqlalchemy_uri

        # No modificar el dataset existente ni sus metricas. Se reutiliza por UUID.
        from superset.commands.dashboard.importers.v1 import ImportDashboardsCommand
        from superset.utils.core import override_user

        contents = {p: yaml.safe_dump(c, allow_unicode=True) for p, c in configs.items()}
        with override_user(user):
            command = ImportDashboardsCommand(contents, overwrite=True)
            if args.validar:
                command.validate()
                print('VALIDACION CORRECTA: no se importo ni modifico ningun objeto.')
            else:
                command.run()
                print('IMPORTACION CORRECTA. Abre Dashboards > Credi - Rendimiento de asesoras.')
            print(json.dumps({'dataset_reutilizado': dataset.id,
                              'conexion_reutilizada': dataset.database.database_name,
                              'dataset_tipo': 'virtual' if dataset.sql else 'fisico'}))


if __name__ == '__main__':
    main()
