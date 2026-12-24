import argparse
import re
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile


def postgres(compose, command, *arguments, **streams):
    subprocess.run(
        [
            *compose, "exec", "-T", "db", "sh", "-ec", command, "sh",
            *arguments,
        ],
        check=True,
        **streams,
    )


def backup(compose, archive):
    if archive.exists():
        raise FileExistsError(f"Backup already exists: {archive}")
    with NamedTemporaryFile(dir=archive.parent, prefix=".postgres-backup-") as output:
        postgres(
            compose,
            'exec pg_dump --no-password -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc',
            stdout=output,
        )
        archive.hardlink_to(output.name)


def restore(compose, archive, database):
    with archive.open("rb") as source:
        postgres(
            compose, "exec pg_restore --list", stdin=source, stdout=subprocess.DEVNULL
        )
        source.seek(0)
        postgres(
            compose,
            'exec createdb --no-password -U "$POSTGRES_USER" -T template0 -- "$1"',
            database,
        )
        postgres(
            compose,
            'exec pg_restore --no-password -U "$POSTGRES_USER" --dbname="$1" '
            "--single-transaction --no-owner --no-privileges",
            database,
            stdin=source,
        )


def test_database(value):
    if len(value) > 63 or not re.fullmatch(r"[a-z][a-z0-9_]*_test", value):
        raise argparse.ArgumentTypeError(
            "Use a lowercase PostgreSQL database name ending in _test"
        )
    return value


def main():
    parser = argparse.ArgumentParser(description="Back up Compose PostgreSQL or restore into a new test database")
    parser.add_argument("--project-name")
    parser.add_argument("--env-file", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)

    backup_command = commands.add_parser("backup")
    backup_command.add_argument("archive", type=Path)

    restore_command = commands.add_parser("restore")
    restore_command.add_argument("archive", type=Path)
    restore_command.add_argument("database", type=test_database)

    args = parser.parse_args()
    compose = ["docker", "compose"]
    if args.project_name:
        compose.extend(("--project-name", args.project_name))
    if args.env_file:
        compose.extend(("--env-file", str(args.env_file)))

    try:
        if args.command == "backup":
            backup(compose, args.archive)
            print(f"Created PostgreSQL backup: {args.archive}")
        else:
            restore(compose, args.archive, args.database)
            print(f"Restored PostgreSQL backup into {args.database}")
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"PostgreSQL {args.command} failed (exit {error.returncode}).\n")
    except OSError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
