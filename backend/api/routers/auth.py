"""Usuarios: registro, inicio y cierre de sesión, y datos del usuario actual."""

from fastapi import APIRouter, Depends, HTTPException, status

from api.schemas import Credentials, LoginResponse, RegisterRequest, UserOut
from core import auth
from db.models import User
from db.repositories import UsernameTakenError

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest):
    """Crea la cuenta con el rol elegido (usuario o administrador). No inicia sesión."""
    try:
        return UserOut.model_validate(auth.registrar(body.username, body.password, body.role))
    except UsernameTakenError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ese usuario ya existe") from exc


@router.post("/login", response_model=LoginResponse)
def login(body: Credentials):
    try:
        token, user = auth.iniciar_sesion(body.username, body.password)
    except auth.CredencialesInvalidas as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario o contraseña incorrectos"
        ) from exc
    # La contraseña se comprueba antes: así no se revela si una cuenta existe y está desactivada.
    if not user.active:
        auth.cerrar_sesion(token)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cuenta desactivada. Contacta con un administrador"
        )
    return LoginResponse(token=token, user=UserOut.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: str = Depends(auth.token_actual)):
    auth.cerrar_sesion(token)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(auth.usuario_actual)):
    """Comprueba la sesión guardada en el navegador al abrir la app."""
    return UserOut.model_validate(user)
