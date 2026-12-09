"""
Registro, inicio de sesión y sesiones de usuario.

- Las contraseñas se guardan con PBKDF2-SHA256 + sal aleatoria (librería estándar, sin dependencias).
- Al iniciar sesión se genera un token aleatorio que el frontend envía en cada petición
  (cabecera `Authorization: Bearer <token>`). En la BD solo se guarda su hash SHA-256, en la
  propia fila del usuario: cada usuario tiene una sola sesión, y entrar desde otro navegador
  cierra la anterior. La caducidad se fija al iniciar sesión y se comprueba en el backend.
- `usuario_actual` es la dependencia de FastAPI que protege los endpoints: sin un token
  válido responde 401.
"""

import hashlib
import hmac
import secrets
from threading import Lock
from time import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import settings
from db.models import User
from db.repositories import UserRepository

repositorio = UserRepository()

ALGORITMO = "pbkdf2_sha256"
ITERACIONES = 600_000

_bearer = HTTPBearer(auto_error=False)


class CredencialesInvalidas(Exception):
    """Usuario inexistente o contraseña incorrecta (no se distingue a propósito)."""


class DemasiadosIntentos(Exception):
    """Demasiados inicios de sesión fallidos seguidos para ese usuario desde esa dirección."""

    def __init__(self, segundos_restantes: int):
        super().__init__(segundos_restantes)
        self.segundos_restantes = segundos_restantes


# Fallos recientes de inicio de sesión: (usuario, dirección) -> instantes de cada fallo.
# Vive en memoria: se reinicia al arrancar el servidor, suficiente para frenar ataques de fuerza bruta
# contra un prototipo de un solo proceso. La clave incluye la dirección para que un tercero no pueda
# bloquear la cuenta de otra persona desde fuera con solo conocer su nombre de usuario.
_fallos: dict[tuple[str, str], list[float]] = {}
_candado_fallos = Lock()


def _fallos_vigentes(clave: tuple[str, str], ahora: float) -> list[float]:
    ventana = settings.login_lockout_minutes * 60
    vigentes = [t for t in _fallos.get(clave, []) if ahora - t < ventana]
    if vigentes:
        _fallos[clave] = vigentes
    else:
        _fallos.pop(clave, None)
    return vigentes


def comprobar_bloqueo(username: str, origen: str) -> None:
    """Lanza DemasiadosIntentos si ese usuario ha superado los fallos permitidos desde ese origen."""
    ahora = time()
    with _candado_fallos:
        vigentes = _fallos_vigentes((username, origen), ahora)
        if len(vigentes) >= settings.login_max_attempts:
            restante = int(vigentes[0] + settings.login_lockout_minutes * 60 - ahora) + 1
            raise DemasiadosIntentos(restante)


def _anotar_fallo(username: str, origen: str) -> None:
    with _candado_fallos:
        _fallos.setdefault((username, origen), []).append(time())


def _olvidar_fallos(username: str, origen: str) -> None:
    with _candado_fallos:
        _fallos.pop((username, origen), None)


def reiniciar_bloqueos() -> None:
    """Vacía el registro de fallos (pruebas)."""
    with _candado_fallos:
        _fallos.clear()


def hashear_password(password: str) -> str:
    sal = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), ITERACIONES).hex()
    return f"{ALGORITMO}${ITERACIONES}${sal}${digest}"


def verificar_password(password: str, guardado: str) -> bool:
    try:
        algoritmo, iteraciones, sal, digest = guardado.split("$")
    except ValueError:
        return False
    if algoritmo != ALGORITMO:
        return False
    calculado = hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), int(iteraciones)).hex()
    return hmac.compare_digest(calculado, digest)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Hash de una contraseña cualquiera: si el usuario no existe se verifica contra él igualmente,
# para que la respuesta tarde lo mismo y no delate qué usuarios existen.
_HASH_FALSO = hashear_password(secrets.token_hex(8))


def registrar(username: str, password: str) -> User:
    """Crea una cuenta de usuario para el registro público."""
    return repositorio.create(username, hashear_password(password))


def iniciar_sesion(username: str, password: str, origen: str = "") -> tuple[str, User]:
    """Comprueba las credenciales y abre una sesión. Devuelve (token, usuario).

    `origen` es la dirección del cliente: tras `LOGIN_MAX_ATTEMPTS` fallos seguidos de ese usuario
    desde ese origen se rechazan los intentos durante `LOGIN_LOCKOUT_MINUTES` (DemasiadosIntentos),
    sin comprobar siquiera la contraseña.
    """
    comprobar_bloqueo(username, origen)
    usuario = repositorio.get_by_username(username)
    if not verificar_password(password, usuario.password_hash if usuario else _HASH_FALSO) or usuario is None:
        _anotar_fallo(username, origen)
        raise CredencialesInvalidas()
    _olvidar_fallos(username, origen)

    token = secrets.token_urlsafe(32)
    expires_at = int(time()) + settings.session_ttl_hours * 3600
    repositorio.set_token(usuario, _hash_token(token), expires_at)
    return token, usuario


def cerrar_sesion(token: str) -> None:
    repositorio.clear_token(_hash_token(token))


def token_actual(credenciales: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    """Dependencia de FastAPI: el token de la cabecera Authorization, o 401 si no viene."""
    if credenciales is None or not credenciales.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inicia sesión para continuar",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credenciales.credentials


def usuario_actual(token: str = Depends(token_actual)) -> User:
    """Devuelve el usuario de una sesión vigente, o 401 si el token ha dejado de valer."""
    usuario = repositorio.get_by_token(_hash_token(token), now=int(time()))
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión ha caducado o ya no es válida. Vuelve a iniciar sesión",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return usuario
