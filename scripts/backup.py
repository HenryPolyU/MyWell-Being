"""Manual, maintenance-mode PostgreSQL/media backups for the Compose deployment."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from typing import Any, BinaryIO, Callable, Generator
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
PSQL = 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1'
PG_DUMP = 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl'
PG_RESTORE = 'exec pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --exit-on-error --no-owner --no-acl'


class BackupError(RuntimeError):
    pass


def run(
    command: list[str], *, stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None, text_input: str | None = None,
) -> bytes:
    try:
        result = subprocess.run(
            command, stdin=stdin, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE,
            input=text_input.encode() if text_input is not None else None, check=False,
        )
    except OSError as error:
        raise BackupError(f"Unable to run {command[0]} ({type(error).__name__}).") from error
    if result.returncode:
        # Docker/SQL errors can contain credentials or research data.
        raise BackupError(f"{command[0]} operation failed (exit {result.returncode}); no command output disclosed.")
    return result.stdout or b""


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def private_directory(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise BackupError("Backup/output directory must be private (chmod 700) and not a symlink.")


def media_path(root: Path, key: str) -> Path:
    relative = PurePosixPath(key)
    if not key or relative.is_absolute() or ".." in relative.parts or "\\" in key:
        raise BackupError("Unsafe path in media archive or database metadata.")
    target = root.joinpath(*relative.parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise BackupError("Media path escapes its storage directory.")
    return target


def pack_media(source: Path, target: Path) -> None:
    with tarfile.open(target, "w:gz", dereference=True) as archive:
        if source.is_symlink():
            raise BackupError("Media storage cannot be a symlink.")
        if not source.exists():
            return
        if source.is_symlink() or not source.is_dir():
            raise BackupError("Media storage must be a regular directory.")
        for path in sorted(source.rglob("*")):
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise BackupError("Media backup refuses symlinks and special files.")
            archive.add(path, arcname=path.relative_to(source).as_posix(), recursive=False)


def unpack_media(source: Path, target: Path) -> None:
    seen: set[str] = set()
    with tarfile.open(source, "r:gz") as archive:
        for member in archive:
            path = media_path(target, member.name)
            if member.name in seen or not (member.isdir() or member.isfile()):
                raise BackupError("Media archive contains duplicate paths, links or special files.")
            seen.add(member.name)
            if member.isdir():
                path.mkdir(mode=0o700, parents=True, exist_ok=True)
            else:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                stream = archive.extractfile(member)
                if stream is None:
                    raise BackupError("Unable to read media archive entry.")
                with stream, path.open("xb") as destination:
                    shutil.copyfileobj(stream, destination)
                path.chmod(0o600)


class Deployment:
    def __init__(self, directory: Path, compose_file: Path | None, project_name: str | None):
        self.directory = directory.resolve()
        self.command = ["docker", "compose", "--project-directory", str(self.directory)]
        if compose_file is not None:
            self.command += ["-f", str(compose_file.resolve())]
        if project_name:
            self.command += ["-p", project_name]
        configuration = json.loads(run(self.command + ["config", "--format", "json"]))
        services = configuration["services"]
        self.image = services["database"]["image"]
        backend = services["backend"]
        storage = PurePosixPath(backend.get("environment", {}).get("MEDIA_STORAGE_DIR") or "/app/results/media")
        if not storage.is_absolute() or ".." in storage.parts:
            raise BackupError("MEDIA_STORAGE_DIR must be an absolute container path.")
        self.media: Path | None = None
        for mount in sorted(backend.get("volumes", []), key=lambda item: len(item["target"]), reverse=True):
            mounted = PurePosixPath(mount["target"])
            if storage.is_relative_to(mounted):
                if mount["type"] != "bind":
                    raise BackupError("Backup currently requires bind-mounted media storage.")
                self.media = Path(mount["source"]).joinpath(*storage.relative_to(mounted).parts)
                break
        if self.media is None or self.media.resolve() == Path("/"):
            raise BackupError("Unable to locate the host media directory from Compose mounts.")
        self.media = self.media.absolute()

    def compose(self, *arguments: str, **kwargs: Any) -> bytes:
        return run(self.command + list(arguments), **kwargs)

    def database(self, command: str, **kwargs: Any) -> bytes:
        return self.compose("exec", "-T", "database", "sh", "-c", command, **kwargs)

    def sql(self, sql: str) -> Any:
        output = self.database(PSQL, text_input=sql)
        return json.loads(output) if output.strip() else None

    def running(self) -> list[str]:
        return self.compose("ps", "--status", "running", "--services").decode().splitlines()

    def wait_database(self) -> None:
        self.database('exec pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"')

    def wait_services(self, services: list[str]) -> None:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            ready = True
            for service in services:
                identifiers = self.compose("ps", "-q", service).decode().split()
                if not identifiers:
                    ready = False
                for identifier in identifiers:
                    state = json.loads(run(["docker", "inspect", "--format", "{{json .State}}", identifier]))
                    if not state["Running"]:
                        raise BackupError("Application service exited during restart; check Compose status.")
                    health = state.get("Health", {}).get("Status")
                    if health == "unhealthy":
                        raise BackupError("Application service is unhealthy after restart; check Compose status.")
                    if health == "starting":
                        ready = False
            if ready:
                return
            time.sleep(2)
        raise BackupError("Application services did not become ready after restart.")


@contextmanager
def operation_lock(deployment: Deployment) -> Generator[None, None, None]:
    path = deployment.directory / ".backup.lock"
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise BackupError("Another backup/verify/restore is running for this project directory.") from error
        yield


def database_state(sql: Callable[[str], Any]) -> dict[str, Any]:
    tables = sql(
        "SELECT coalesce(json_agg(tablename ORDER BY tablename), '[]'::json) "
        "FROM pg_tables WHERE schemaname='public';"
    )
    counts = {}
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        counts[table] = sql(f"SELECT to_json(count(*)) FROM public.{quoted};")
    versions = sql("SELECT json_agg(version_num ORDER BY version_num) FROM alembic_version;") if "alembic_version" in tables else []
    return {"tables": counts, "alembic_versions": versions}


def check_media(sql: Callable[[str], Any], root: Path) -> int:
    tables = sql(
        "SELECT to_json(EXISTS(SELECT 1 FROM information_schema.tables "
        "WHERE table_schema='public' AND table_name='media_artifacts'));"
    )
    if not tables:
        return 0
    records = sql(
        "SELECT coalesce(json_agg(json_build_object("
        "'key', storage_key, 'size', size_bytes, 'sha256', sha256)), '[]'::json) FROM media_artifacts;"
    )
    for record in records:
        path = media_path(root, record["key"])
        if not path.is_file() or path.is_symlink():
            raise BackupError("A database-referenced media file is missing or unsafe.")
        if path.stat().st_size != record["size"] or digest(path) != record["sha256"]:
            raise BackupError("A database-referenced media file has incorrect size or SHA-256.")
    return len(records)


def load_backup(directory: Path) -> dict[str, Any]:
    if directory.name.endswith(".partial") or directory.is_symlink() or not directory.is_dir():
        raise BackupError("Backup must be a completed, regular directory.")
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink():
        raise BackupError("Backup manifest cannot be a symlink.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict) or manifest.get("format") != 1
        or not isinstance(manifest.get("database_state"), dict)
        or not isinstance(manifest.get("sha256"), dict)
    ):
        raise BackupError("Unsupported backup manifest.")
    for name in ("database.dump", "media.tar.gz"):
        path = directory / name
        if path.is_symlink() or not path.is_file() or digest(path) != manifest["sha256"].get(name):
            raise BackupError("Backup file is missing, unsafe or failed SHA-256 validation.")
    return manifest


def create_backup(deployment: Deployment, output: Path) -> Path:
    media = deployment.media
    assert media is not None
    if output.resolve().is_relative_to(media.resolve()):
        raise BackupError("Backup output cannot be inside media storage.")
    private_directory(output)
    deployment.wait_database()
    active = deployment.running()
    running = [service for service in ("backend", "frontend") if service in active]
    name = datetime.now(timezone.utc).strftime("backup-%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
    staging = output / f".{name}.partial"
    staging.mkdir(mode=0o700)
    try:
        if running:
            print("Stopping application services for a consistent backup...", flush=True)
            deployment.compose("stop", "--timeout", "120", *running)
        if {"backend", "frontend"}.intersection(deployment.running()):
            raise BackupError("Application services must remain stopped during the snapshot.")
        state = database_state(deployment.sql)
        if "users" not in state["tables"] or not state["alembic_versions"]:
            raise BackupError("Expected a migrated MyWellBeing database; refusing an empty/unrecognized backup.")
        check_media(deployment.sql, media)
        with (staging / "database.dump").open("xb") as destination:
            deployment.database(PG_DUMP, stdout=destination)
        pack_media(media, staging / "media.tar.gz")
        manifest = {
            "format": 1, "created_at": datetime.now(timezone.utc).isoformat(),
            "postgres_image": deployment.image, "database_state": state,
            "sha256": {name: digest(staging / name) for name in ("database.dump", "media.tar.gz")},
        }
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for path in staging.iterdir():
            path.chmod(0o600)
            with path.open("rb") as source:
                os.fsync(source.fileno())
        complete = output / name
        staging.rename(complete)
        descriptor = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        print(f"Backup completed: {complete}", flush=True)
        return complete
    except BaseException:
        print(f"Backup failed/interrupted. Any incomplete output is at {staging}; do not restore it.", file=sys.stderr)
        raise
    finally:
        if running:
            print("Restarting previously running application services...", flush=True)
            deployment.compose("start", *running)
            deployment.wait_services(running)


@contextmanager
def restored_copy(
    deployment: Deployment, backup: Path, scratch: Path,
) -> Generator[tuple[Callable[[str], Any], dict[str, Any]], None, None]:
    manifest = load_backup(backup)
    unpack_media(backup / "media.tar.gz", scratch)
    container = "mywellbeing-restore-check-" + uuid4().hex
    started = False
    try:
        run([
            "docker", "run", "--rm", "-d", "--network", "none", "--name", container,
            "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_DB=verification",
            deployment.image,
        ])
        started = True
        for _attempt in range(60):
            try:
                run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "verification"])
                break
            except BackupError:
                time.sleep(1)
        else:
            raise BackupError("Disposable PostgreSQL did not become ready.")
        with (backup / "database.dump").open("rb") as source:
            run([
                "docker", "exec", "-i", container, "pg_restore", "-U", "postgres", "-d", "verification",
                "--exit-on-error", "--no-owner", "--no-acl",
            ], stdin=source)

        def sql(statement: str) -> Any:
            output = run([
                "docker", "exec", "-i", container, "psql", "-X", "-U", "postgres", "-d", "verification",
                "-At", "-v", "ON_ERROR_STOP=1",
            ], text_input=statement)
            return json.loads(output) if output.strip() else None

        if database_state(sql) != manifest["database_state"]:
            raise BackupError("Restored table counts or migration versions differ from the backup.")
        media_count = check_media(sql, scratch)
        print(f"Restore drill passed: table counts, migration versions and {media_count} referenced media files.", flush=True)
        yield sql, manifest
    finally:
        if started:
            run(["docker", "stop", "--time", "30", container])


def verify_backup(deployment: Deployment, backup: Path, scratch_parent: Path) -> None:
    private_directory(scratch_parent)
    scratch = scratch_parent / (".restore-check-" + uuid4().hex)
    scratch.mkdir(mode=0o700)
    try:
        with restored_copy(deployment, backup, scratch):
            pass
    finally:
        shutil.rmtree(scratch)


def restore_backup(deployment: Deployment, backup: Path, scratch_parent: Path) -> None:
    media = deployment.media
    assert media is not None
    deployment.wait_database()
    if {"backend", "frontend"}.intersection(deployment.running()):
        raise BackupError("Stop backend and frontend explicitly before restoring.")
    if database_state(deployment.sql)["tables"]:
        raise BackupError("Restore requires an EMPTY public schema. No existing database will be overwritten.")
    if media.exists() and (media.is_symlink() or not media.is_dir() or any(media.iterdir())):
        raise BackupError("Restore requires an absent or empty media directory. Existing files are never overwritten.")
    private_directory(scratch_parent)
    scratch = scratch_parent / (".restore-check-" + uuid4().hex)
    scratch.mkdir(mode=0o700)
    try:
        with restored_copy(deployment, backup, scratch) as (_sql, manifest):
            # Recheck after the potentially long drill, before changing the target.
            if database_state(deployment.sql)["tables"] or {"backend", "frontend"}.intersection(deployment.running()):
                raise BackupError("Restore target changed during validation; refusing to continue.")
            media.mkdir(mode=0o700, parents=True, exist_ok=True)
            if any(media.iterdir()):
                raise BackupError("Media target changed during validation; refusing to continue.")
            with (backup / "database.dump").open("rb") as source:
                deployment.database(PG_RESTORE + " --single-transaction", stdin=source)
            if database_state(deployment.sql) != manifest["database_state"]:
                raise BackupError("Target table counts do not match. Keep application services stopped.")
            for path in scratch.iterdir():
                shutil.move(str(path), str(media / path.name))
            check_media(deployment.sql, media)
            # A recovered backup must not resurrect old login credentials.
            deployment.sql("UPDATE auth_sessions SET revoked_at=now() WHERE revoked_at IS NULL;")
        print("Restore completed. All recovered login sessions are revoked. Services remain stopped; start them after inspection.", flush=True)
    except BaseException:
        print("Restore failed/interrupted. Keep services stopped; target may be partially restored. Do not retry into a non-empty target.", file=sys.stderr)
        raise
    finally:
        shutil.rmtree(scratch)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-directory", type=Path, default=ROOT)
    parser.add_argument("--compose-file", type=Path)
    parser.add_argument("--project-name")
    commands = parser.add_subparsers(dest="action", required=True)
    backup = commands.add_parser("backup", help="Stop app services, back up DB and media, then restart those services.")
    backup.add_argument("--output", type=Path, required=True)
    for action in ("verify", "restore"):
        command = commands.add_parser(action, help="Verify in disposable PostgreSQL." if action == "verify" else "Restore ONLY into an empty, stopped target.")
        command.add_argument("backup", type=Path)
        command.add_argument("--scratch", type=Path, required=True, help="Private directory with space for unpacked media.")
        if action == "restore":
            command.add_argument("--confirm-empty-target", action="store_true", required=True)
    arguments = parser.parse_args()
    os.umask(0o077)
    try:
        deployment = Deployment(arguments.project_directory, arguments.compose_file, arguments.project_name)
        with operation_lock(deployment):
            if arguments.action == "backup":
                create_backup(deployment, arguments.output.absolute())
            elif arguments.action == "verify":
                verify_backup(deployment, arguments.backup.absolute(), arguments.scratch.absolute())
            else:
                restore_backup(deployment, arguments.backup.absolute(), arguments.scratch.absolute())
    except (BackupError, OSError, ValueError, KeyError, tarfile.TarError) as error:
        # Avoid dumping tracebacks or SQL output containing sensitive information.
        message = str(error) if isinstance(error, BackupError) else type(error).__name__
        print(f"ERROR: {message}", file=sys.stderr)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        print("ERROR: Operation interrupted. Check Compose status before continuing.", file=sys.stderr)
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()
