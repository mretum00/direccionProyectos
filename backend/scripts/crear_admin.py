"""Da el rol de administrador a un usuario ya registrado.

Uso, desde la raíz del repositorio:
    python backend/scripts/crear_admin.py <usuario>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # carpeta backend/

from db.models import init_app_db  # noqa: E402
from db.repositories import UserRepository  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        print("Uso: python backend/scripts/crear_admin.py <usuario>")
        sys.exit(1)

    nombre = sys.argv[1].strip().lower()
    init_app_db()
    repo = UserRepository()
    user = repo.get_by_username(nombre)
    if user is None:
        print(f"No existe el usuario '{nombre}'. Regístralo primero desde la aplicación.")
        sys.exit(1)

    if not user.active:
        print(f"La cuenta '{nombre}' está desactivada.")
        sys.exit(1)

    repo.update_account(user.id, role="admin")
    print(f"'{nombre}' ahora es administrador.")


if __name__ == "__main__":
    main()
