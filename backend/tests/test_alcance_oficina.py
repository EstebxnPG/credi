"""Seguridad del selector de oficina del administrador.

Garantías que se prueban:
- Una asesora SIEMPRE queda limitada a su oficina, aunque mande el header
  X-Oficina-Activa o un oficina_id de otra oficina.
- El administrador sin selector ve todas las oficinas; con selector, solo esa.
"""
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.core.alcance import oficina_alcance
from app.core.dependencies import resolver_oficina_activa
from app.db.models.notificacion import Notificacion
from app.db.models.pensionado import Pensionado
from app.services.documento_service import _documentos_query
from app.services.notificacion_service import _alcance as alcance_notificaciones
from app.services.pendiente_credito_service import _pendientes_query
from app.services.refinanciacion_service import _query_oportunidades_credito_nuevo
from app.services.reporte_service import _base_creditos_query, _scope_oficina
from app.services.seguimiento_service import _seguimientos_query

OFICINA_PROPIA = 1
OTRA_OFICINA = 2


def asesora_que_intenta_cruzarse():
    # Simula una asesora de la oficina 1 que manipuló el header hacia la 2.
    return SimpleNamespace(id=10, rol="asesora", oficina_id=OFICINA_PROPIA, oficina_activa_id=OTRA_OFICINA)


def admin(oficina_activa_id=None):
    return SimpleNamespace(id=1, rol="administrador", oficina_id=OFICINA_PROPIA, oficina_activa_id=oficina_activa_id)


def sql(query) -> str:
    return str(
        query.statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )


def filtra_oficina(texto_sql: str, oficina_id: int) -> bool:
    return re.search(rf"\boficina_id = {oficina_id}\b|\boficinas\.id = {oficina_id}\b", texto_sql) is not None


def filtra_alguna_oficina(texto_sql: str) -> bool:
    return re.search(r"\boficina_id = \d+|\boficinas\.id = \d+", texto_sql) is not None


class OficinaAlcanceTests(unittest.TestCase):
    def test_asesora_siempre_queda_en_su_oficina(self):
        usuario = asesora_que_intenta_cruzarse()
        self.assertEqual(oficina_alcance(usuario), OFICINA_PROPIA)
        self.assertEqual(oficina_alcance(usuario, OTRA_OFICINA), OFICINA_PROPIA)

    def test_rol_desconocido_se_trata_como_no_administrador(self):
        usuario = SimpleNamespace(rol="otro", oficina_id=OFICINA_PROPIA, oficina_activa_id=OTRA_OFICINA)
        self.assertEqual(oficina_alcance(usuario, OTRA_OFICINA), OFICINA_PROPIA)

    def test_admin_sin_selector_ve_todas(self):
        self.assertIsNone(oficina_alcance(admin()))

    def test_admin_con_selector_ve_esa_oficina(self):
        self.assertEqual(oficina_alcance(admin(OTRA_OFICINA)), OTRA_OFICINA)

    def test_filtro_explicito_del_admin_tiene_prioridad(self):
        self.assertEqual(oficina_alcance(admin(OFICINA_PROPIA), OTRA_OFICINA), OTRA_OFICINA)


class ResolverOficinaActivaTests(unittest.TestCase):
    def test_header_de_asesora_se_ignora_sin_consultar_bd(self):
        db = MagicMock()
        usuario = SimpleNamespace(rol="asesora", oficina_id=OFICINA_PROPIA)
        self.assertIsNone(resolver_oficina_activa(db, usuario, str(OTRA_OFICINA)))
        db.execute.assert_not_called()

    def test_admin_con_oficina_activa_valida(self):
        db = MagicMock()
        db.execute.return_value.scalar_one_or_none.return_value = OTRA_OFICINA
        self.assertEqual(resolver_oficina_activa(db, admin(), str(OTRA_OFICINA)), OTRA_OFICINA)

    def test_admin_con_oficina_inexistente_o_inactiva_ve_todas(self):
        db = MagicMock()
        db.execute.return_value.scalar_one_or_none.return_value = None
        self.assertIsNone(resolver_oficina_activa(db, admin(), "99"))

    def test_admin_con_valor_invalido_o_vacio_ve_todas(self):
        db = MagicMock()
        self.assertIsNone(resolver_oficina_activa(db, admin(), "abc"))
        self.assertIsNone(resolver_oficina_activa(db, admin(), ""))
        self.assertIsNone(resolver_oficina_activa(db, admin(), None))
        db.execute.assert_not_called()


class ConsultasNoCruzanOficinasTests(unittest.TestCase):
    """Compila el SQL real de cada consulta de listado (sin base de datos)."""

    def setUp(self):
        self.db = Session()

    def tearDown(self):
        self.db.close()

    def consultas(self, usuario, oficina_id=None):
        return {
            "documentos": _documentos_query(self.db, usuario, oficina_id=oficina_id),
            "pendientes": _pendientes_query(self.db, usuario, oficina_id=oficina_id),
            "seguimientos": _seguimientos_query(self.db, usuario, oficina_id=oficina_id),
            "notificaciones": alcance_notificaciones(self.db.query(Notificacion), usuario, oficina_id),
            "pensionados_reporte": _scope_oficina(self.db.query(Pensionado), Pensionado, usuario, oficina_id),
            "oportunidades_credito_nuevo": _query_oportunidades_credito_nuevo(self.db, usuario)[0],
        }

    def test_asesora_no_ve_otra_oficina_ni_con_header_ni_con_parametro(self):
        for oficina_id in (None, OTRA_OFICINA):
            for nombre, query in self.consultas(asesora_que_intenta_cruzarse(), oficina_id).items():
                with self.subTest(consulta=nombre, oficina_id=oficina_id):
                    texto = sql(query)
                    self.assertTrue(filtra_oficina(texto, OFICINA_PROPIA), texto)
                    self.assertFalse(filtra_oficina(texto, OTRA_OFICINA), texto)

    def test_admin_con_selector_solo_ve_esa_oficina(self):
        for nombre, query in self.consultas(admin(OTRA_OFICINA)).items():
            with self.subTest(consulta=nombre):
                texto = sql(query)
                self.assertTrue(filtra_oficina(texto, OTRA_OFICINA), texto)
                self.assertFalse(filtra_oficina(texto, OFICINA_PROPIA), texto)

    def test_admin_sin_selector_ve_todas_las_oficinas(self):
        for nombre, query in self.consultas(admin()).items():
            with self.subTest(consulta=nombre):
                self.assertFalse(filtra_alguna_oficina(sql(query)), nombre)

    def test_dashboard_asesora_solo_sus_creditos(self):
        texto = sql(_base_creditos_query(self.db, asesora_que_intenta_cruzarse()))
        self.assertIn("asesor_id = 10", texto)
        self.assertFalse(filtra_oficina(texto, OTRA_OFICINA), texto)

    def test_dashboard_admin_con_selector(self):
        texto = sql(_base_creditos_query(self.db, admin(OTRA_OFICINA)))
        self.assertTrue(filtra_oficina(texto, OTRA_OFICINA), texto)
        self.assertFalse(filtra_alguna_oficina(sql(_base_creditos_query(self.db, admin()))))

    def test_notificacion_puntual_no_depende_del_selector(self):
        texto_admin = sql(alcance_notificaciones(self.db.query(Notificacion), admin(OTRA_OFICINA), listado=False))
        self.assertFalse(filtra_alguna_oficina(texto_admin), texto_admin)
        texto_asesora = sql(
            alcance_notificaciones(self.db.query(Notificacion), asesora_que_intenta_cruzarse(), listado=False)
        )
        self.assertTrue(filtra_oficina(texto_asesora, OFICINA_PROPIA), texto_asesora)
        self.assertFalse(filtra_oficina(texto_asesora, OTRA_OFICINA), texto_asesora)


if __name__ == "__main__":
    unittest.main()
