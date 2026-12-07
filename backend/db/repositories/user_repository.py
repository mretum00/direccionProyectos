"""Repositorio de la tabla `users` (usuarios y su sesión: hash del token)."""

from peewee import IntegrityError

from db.models import User, ahora_iso, app_db


class UsernameTakenError(Exception):
    """Ya existe un usuario con ese nombre."""


class UserRepository:
    def create(self, username: str, password_hash: str, role: str = "user") -> User:
        """Crea el usuario. Lanza UsernameTakenError si el nombre ya está cogido."""
        try:
            with app_db.connection_context():
                return User.create(
                    username=username, password_hash=password_hash, created_at=ahora_iso(), role=role
                )
        except IntegrityError as exc:
            raise UsernameTakenError(username) from exc

    def get_by_username(self, username: str) -> User | None:
        with app_db.connection_context():
            return User.get_or_none(User.username == username)

    def set_token(self, user: User, token_hash: str, expires_at: int) -> None:
        """Guarda la sesión nueva con su caducidad y sustituye la anterior."""
        with app_db.connection_context():
            User.update(token_hash=token_hash, token_expires_at=expires_at).where(User.id == user.id).execute()

    def get_by_token(self, token_hash: str, *, now: int) -> User | None:
        """Devuelve la cuenta activa si el token existe y sigue vigente."""
        with app_db.connection_context():
            return User.get_or_none(
                (User.token_hash == token_hash) & User.active & (User.token_expires_at > now)
            )

    def clear_token(self, token_hash: str) -> None:
        """Cierra la sesión de ese token (si existe)."""
        with app_db.connection_context():
            User.update(token_hash=None, token_expires_at=None).where(User.token_hash == token_hash).execute()

    def get_by_id(self, user_id: int) -> User | None:
        with app_db.connection_context():
            return User.get_or_none(User.id == user_id)

    def list_all(self) -> list[User]:
        """Todas las cuentas, para la administración."""
        with app_db.connection_context():
            return list(User.select().order_by(User.id))

    def count_active_admins(self) -> int:
        with app_db.connection_context():
            return User.select().where((User.role == "admin") & (User.active == True)).count()  # noqa: E712

    def update_account(self, user_id: int, *, role: str | None = None, active: bool | None = None) -> User | None:
        """Cambia el rol o el estado de una cuenta. Desactivarla cierra también su sesión."""
        cambios = {}
        if role is not None:
            cambios["role"] = role
        if active is not None:
            cambios["active"] = active
            if not active:
                cambios["token_hash"] = None
                cambios["token_expires_at"] = None
        with app_db.connection_context():
            if cambios:
                User.update(**cambios).where(User.id == user_id).execute()
            return User.get_or_none(User.id == user_id)