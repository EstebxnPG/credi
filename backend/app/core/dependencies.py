from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import JWTError
from app.db.session import get_db
from app.db.models.oficina import Oficina
from app.db.models.usuario import Usuario
from app.core.alcance import es_administrador
from app.core.security import decode_token
from sqlalchemy import select

bearer_scheme = HTTPBearer()


def resolver_oficina_activa(db: Session, usuario: Usuario, valor_header: str | None) -> int | None:
    """Oficina elegida en el selector del navbar.

    Solo aplica a administradores: para cualquier otro rol se ignora el header
    (su alcance lo fija siempre su propia oficina). Un valor inválido o de una
    oficina inactiva se ignora y el administrador vuelve a ver todas.
    """
    if not es_administrador(usuario) or not valor_header:
        return None
    try:
        oficina_id = int(valor_header)
    except ValueError:
        return None
    existe = db.execute(
        select(Oficina.id).where(Oficina.id == oficina_id, Oficina.is_active == True)  # noqa: E712
    ).scalar_one_or_none()
    return oficina_id if existe is not None else None


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    x_oficina_activa: str | None = Header(None),
) -> Usuario:
    """
    Esta función se inyecta en cualquier endpoint que requiera autenticación.
    FastAPI la ejecuta automáticamente antes de llegar al endpoint.
    """
    token = credentials.credentials
    try:
        payload = decode_token(token)
        usuario_id: str = payload.get("sub")
        if not usuario_id:
            raise HTTPException(status_code=401, detail="Token inválido")
    except JWTError:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    stmt = select(Usuario).where(
        Usuario.id == int(usuario_id),
        Usuario.is_active == True
    )
    usuario = db.execute(stmt).scalar_one_or_none()
    if not usuario:
        raise HTTPException(status_code=401, detail="Usuario no encontrado")

    # Atributo de la petición, no se guarda en la base de datos.
    usuario.oficina_activa_id = resolver_oficina_activa(db, usuario, x_oficina_activa)
    return usuario

def solo_admin(current_user: Usuario = Depends(get_current_user)) -> Usuario:
    """Dependencia que además exige rol administrador"""
    if current_user.rol != "administrador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo administradores pueden realizar esta acción"
        )
    return current_user