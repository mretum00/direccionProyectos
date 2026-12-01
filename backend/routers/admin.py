"""Administración de cuentas (solo rol admin).

El administrador gestiona cuentas: no puede ver las conversaciones de otros usuarios.
Las cuentas no se borran, se desactivan: borrar un usuario eliminaría en cascada su historial.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from db.models import User
from db.repositories import UserRepository
from models.schemas import AccountUpdate, UserOut, UsersListResponse
from routers.auth import _user_out
from services import auth

usuarios = UserRepository()


def requerir_admin(user: User = Depends(auth.usuario_actual)) -> User:
    """Sin sesión: 401 (lo da usuario_actual). Con sesión pero sin rol admin: 403."""
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede hacer esto")
    return user


router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(requerir_admin)])


@router.get("/users", response_model=UsersListResponse)
def list_users():
    return UsersListResponse(users=[_user_out(u) for u in usuarios.list_all()])


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: AccountUpdate, admin: User = Depends(requerir_admin)):
    objetivo = usuarios.get_by_id(user_id)
    if objetivo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    pierde_admin = body.role == "user" or body.active is False
    if objetivo.id == admin.id and pierde_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes quitarte el rol de administrador ni desactivar tu propia cuenta",
        )
    if objetivo.role == "admin" and objetivo.active and pierde_admin and usuarios.count_active_admins() <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Debe quedar al menos un administrador activo"
        )

    return _user_out(usuarios.update_account(user_id, role=body.role, active=body.active))