"""Create, verify and restore SQLite backups without replacing live databases."""

import argparse
import datetime
import sqlite3
from pathlib import Path

from sqlalchemy.engine import make_url

from backend.database.connection import DATABASE_URL


def sqlite_path(database_url: str = DATABASE_URL) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise ValueError("El backup en línea solo admite bases SQLite.")
    path = Path(url.database)
    return path if path.is_absolute() else Path.cwd() / path


def create_backup(source: Path, destination: Path) -> Path:
    if not source.is_file():
        raise FileNotFoundError(f"No existe la base de datos: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"El backup ya existe: {destination}")
    try:
        with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
            src.backup(dst)
        verify_backup(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def verify_backup(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"No existe el archivo: {path}")
    with sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True) as db:
        result = db.execute("PRAGMA integrity_check").fetchone()
    if not result or result[0] != "ok":
        raise ValueError(f"La verificación SQLite falló: {result[0] if result else 'sin respuesta'}")


def restore_backup(source: Path, destination: Path) -> Path:
    verify_backup(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"El destino ya existe y no será reemplazado: {destination}")
    with sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True) as src:
        with sqlite3.connect(destination) as dst:
            src.backup(dst)
    verify_backup(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description="Gestión segura de backups SQLite de DeepClimate")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Crear backup consistente de la base configurada")
    create.add_argument("--output", type=Path)
    verify = commands.add_parser("verify", help="Verificar integridad SQLite")
    verify.add_argument("path", type=Path)
    restore = commands.add_parser("restore", help="Restaurar a un archivo nuevo sin sobrescribir")
    restore.add_argument("source", type=Path)
    restore.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "create":
        source = sqlite_path()
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination = args.output or source.parent / "backups" / f"{source.stem}.{stamp}.db"
        print(create_backup(source, destination))
    elif args.command == "verify":
        verify_backup(args.path)
        print(f"Integrity check passed: {args.path}")
    else:
        print(restore_backup(args.source, args.destination))


if __name__ == "__main__":
    main()
