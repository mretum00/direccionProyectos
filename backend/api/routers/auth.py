"""Usuarios: registro, inicio y cierre de sesión, y datos del usuario actual."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from api.schemas import Credentials, LoginResponse, RegisterRequest, UserOut
from core import auth
from db.models import User
from db.repositories import UsernameTakenError

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest):
    """Crea una cuenta de usuario. No inicia sesión."""
    try:
        return UserOut.model_validate(auth.registrar(body.username, body.password))
    except UsernameTakenError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ese usuario ya existe") from exc


@router.post("/login", response_model=LoginResponse)
def login(body: Credentials, request: Request):
    origen = request.client.host if request.client else ""
    try:
        token, user = auth.iniciar_sesion(body.username, body.password, origen)
    except auth.DemasiadosIntentos as exc:
        minutos = max(1, -(-exc.segundos_restantes // 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Demasiados intentos fallidos. Vuelve a intentarlo dentro de {minutos} min",
            headers={"Retry-After": str(exc.segundos_restantes)},
        ) from exc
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
