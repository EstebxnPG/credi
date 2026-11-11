"""Regla central de alcance por oficina para listados, métricas y exportaciones.

Seguridad:
- Cualquier usuario que NO sea administrador queda SIEMPRE limitado a su
  propia oficina. Ni el header ``X-Oficina-Activa`` ni un ``oficina_id`` en la
  URL pueden cambiar eso.
- El administrador ve todas las oficinas, salvo que elija una en el selector
  del navbar (``oficina_activa_id``) o pida una explícita por parámetro.

Esta regla solo decide qué se LISTA. Los permisos para abrir o editar un
registro puntual siguen en cada servicio y no dependen del selector.
"""

ROL_ADMINISTRADOR = "administrador"


def es_administrador(usuario) -> bool:
    return usuario is not None and usuario.rol == ROL_ADMINISTRADOR


def oficina_alcance(usuario, oficina_id: int | None = None) -> int | None:
    """Oficina por la que se debe filtrar, o ``None`` para no filtrar.

    - Sin usuario (llamadas internas): respeta ``oficina_id`` tal cual.
    - No administrador: su oficina, ignorando cualquier otra entrada.
    - Administrador: ``oficina_id`` explícito > oficina activa > todas.
    """
    if usuario is None:
        return oficina_id
    if not es_administrador(usuario):
        return usuario.oficina_id
    if oficina_id is not None:
        return oficina_id
    return getattr(usuario, "oficina_activa_id", None)
