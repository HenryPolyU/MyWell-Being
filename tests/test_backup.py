import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from scripts import backup


def manifest(directory, *, media=True):
    directory.mkdir(mode=0o700)
    (directory / "database.dump").write_bytes(b"test dump")
    if media:
        with tarfile.open(directory / "media.tar.gz", "w:gz"):
            pass
    content = {
        "format": 1, "database_state": {"tables": {"users": 1}, "alembic_versions": ["test"]},
        "sha256": {name: backup.digest(directory / name) for name in ("database.dump", "media.tar.gz") if (directory / name).exists()},
    }
    (directory / "manifest.json").write_text(json.dumps(content))
    return content


@pytest.mark.parametrize("filename", ["database.dump", "media.tar.gz"])
def test_backup_checksum_rejects_modified_payload(tmp_path, filename):
    directory = tmp_path / "backup"
    manifest(directory)
    assert backup.load_backup(directory)["format"] == 1
    (directory / filename).write_bytes(b"damaged")
    with pytest.raises(backup.BackupError, match="SHA-256"):
        backup.load_backup(directory)


def test_backup_rejects_missing_file_and_symlinks(tmp_path):
    directory = tmp_path / "backup"
    manifest(directory, media=False)
    with pytest.raises(backup.BackupError):
        backup.load_backup(directory)
    (directory / "media.tar.gz").symlink_to(directory / "database.dump")
    with pytest.raises(backup.BackupError):
        backup.load_backup(directory)


@pytest.mark.parametrize("value", [[], None, {"format": 99}, {"format": 1, "database_state": {}, "sha256": []}])
def test_invalid_manifest_is_rejected_explicitly(tmp_path, value):
    directory = tmp_path / "backup"
    manifest(directory)
    (directory / "manifest.json").write_text(json.dumps(value))
    with pytest.raises(backup.BackupError, match="Unsupported"):
        backup.load_backup(directory)


def test_partial_backup_is_never_accepted(tmp_path):
    directory = tmp_path / ".backup-test.partial"
    manifest(directory)
    with pytest.raises(backup.BackupError, match="completed"):
        backup.load_backup(directory)


@pytest.mark.parametrize("name", ["../outside", "/absolute", "safe/../../outside", r"safe\outside"])
def test_archive_rejects_traversal(tmp_path, name):
    archive_path = tmp_path / "media.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        item = tarfile.TarInfo(name)
        item.size = 4
        archive.addfile(item, io.BytesIO(b"data"))
    target = tmp_path / "target"
    target.mkdir()
    with pytest.raises(backup.BackupError, match="Unsafe path"):
        backup.unpack_media(archive_path, target)


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE])
def test_archive_rejects_links_and_special_files(tmp_path, kind):
    archive_path = tmp_path / "media.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        item = tarfile.TarInfo("unsafe")
        item.type = kind
        item.linkname = "/etc/passwd"
        archive.addfile(item)
    with pytest.raises(backup.BackupError, match="links or special files"):
        backup.unpack_media(archive_path, tmp_path / "target")


def test_archive_roundtrip_includes_empty_directories_and_private_files(tmp_path):
    source = tmp_path / "source"
    (source / "session-id").mkdir(parents=True)
    (source / "session-id" / "voice.webm").write_bytes(b"example media")
    (source / "empty").mkdir()
    (source / ".hidden").write_bytes(b"hidden media")
    archive = tmp_path / "media.tar.gz"
    backup.pack_media(source, archive)
    target = tmp_path / "target"
    target.mkdir()
    backup.unpack_media(archive, target)
    assert (target / "session-id" / "voice.webm").read_bytes() == b"example media"
    assert stat.S_IMODE((target / "session-id" / "voice.webm").stat().st_mode) == 0o600
    assert (target / "empty").is_dir()
    assert (target / ".hidden").read_bytes() == b"hidden media"


def test_source_symlink_is_not_followed(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "link").symlink_to("/etc/passwd")
    with pytest.raises(backup.BackupError, match="symlinks"):
        backup.pack_media(source, tmp_path / "media.tar.gz")


def test_private_output_required(tmp_path):
    directory = tmp_path / "shared"
    directory.mkdir(mode=0o755)
    with pytest.raises(backup.BackupError, match="private"):
        backup.private_directory(directory)


def test_operation_lock_prevents_overlapping_commands(tmp_path):
    deployment = MagicMock(directory=tmp_path)
    with backup.operation_lock(deployment):
        with pytest.raises(backup.BackupError, match="Another backup"):
            with backup.operation_lock(deployment):
                pytest.fail("A second backup acquired the lock")
    with backup.operation_lock(deployment):
        pass


@pytest.mark.parametrize("failure", [backup.BackupError("dump failed"), KeyboardInterrupt()])
def test_backup_failure_or_interruption_restarts_previously_running_services(tmp_path, monkeypatch, failure):
    deployment = MagicMock(media=tmp_path / "media", image="postgres:16-alpine")
    deployment.running.side_effect = [["database", "backend"], ["database"]]
    monkeypatch.setattr(backup, "database_state", lambda sql: {
        "tables": {"users": 1}, "alembic_versions": ["test"],
    })
    monkeypatch.setattr(backup, "check_media", lambda sql, root: 0)
    deployment.database.side_effect = failure
    with pytest.raises(type(failure)):
        backup.create_backup(deployment, tmp_path / "backups")
    deployment.compose.assert_any_call("stop", "--timeout", "120", "backend")
    deployment.compose.assert_any_call("start", "backend")
    deployment.wait_services.assert_called_once_with(["backend"])
    assert not list((tmp_path / "backups").glob("backup-*"))


def test_backup_does_not_start_services_that_were_already_stopped(tmp_path, monkeypatch):
    deployment = MagicMock(media=tmp_path / "media", image="postgres:16-alpine")
    deployment.running.return_value = ["database"]
    monkeypatch.setattr(backup, "database_state", lambda sql: {"tables": {}, "alembic_versions": []})
    with pytest.raises(backup.BackupError, match="unrecognized"):
        backup.create_backup(deployment, tmp_path / "backups")
    deployment.compose.assert_not_called()


@pytest.mark.parametrize("unsafe", ["running", "database", "media"])
def test_restore_never_overwrites_existing_target(tmp_path, monkeypatch, unsafe):
    media = tmp_path / "media"
    media.mkdir()
    if unsafe == "media":
        (media / "existing").write_text("preserve")
    deployment = MagicMock(media=media)
    deployment.running.return_value = ["backend"] if unsafe == "running" else ["database"]
    monkeypatch.setattr(backup, "database_state", lambda sql: {"tables": {"users": 1} if unsafe == "database" else {}})
    with pytest.raises(backup.BackupError):
        backup.restore_backup(deployment, tmp_path / "backup", tmp_path / "scratch")
    deployment.database.assert_not_called()
    if unsafe == "media":
        assert (media / "existing").read_text() == "preserve"


def test_media_check_detects_missing_or_corrupted_files(tmp_path):
    data = b"media content"
    sha = hashlib.sha256(data).hexdigest()
    sql = MagicMock(side_effect=[True, [{"key": "session/voice.webm", "size": len(data), "sha256": sha}]])
    with pytest.raises(backup.BackupError, match="missing"):
        backup.check_media(sql, tmp_path)
    (tmp_path / "session").mkdir()
    (tmp_path / "session" / "voice.webm").write_bytes(data)
    sql.reset_mock(side_effect=True)
    sql.side_effect = [True, [{"key": "session/voice.webm", "size": len(data), "sha256": sha}]]
    assert backup.check_media(sql, tmp_path) == 1
    (tmp_path / "session" / "voice.webm").write_bytes(b"x" * len(data))
    sql.side_effect = [True, [{"key": "session/voice.webm", "size": len(data), "sha256": sha}]]
    with pytest.raises(backup.BackupError, match="SHA-256"):
        backup.check_media(sql, tmp_path)


def test_failed_commands_do_not_disclose_sql_or_credentials(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(
        args[0], 1, stdout=b"private research data", stderr=b"password=private",
    ))
    with pytest.raises(backup.BackupError) as failure:
        backup.run(["docker", "exec"])
    assert "private" not in str(failure.value)


def test_media_location_respects_compose_mount_and_override(tmp_path, monkeypatch):
    configuration = {"services": {
        "database": {"image": "postgres:16-alpine"},
        "backend": {
            "environment": {"MEDIA_STORAGE_DIR": "/private/uploads"},
            "volumes": [
                {"type": "bind", "source": str(tmp_path / "results"), "target": "/app/results"},
                {"type": "bind", "source": str(tmp_path / "private"), "target": "/private"},
            ],
        },
    }}
    monkeypatch.setattr(backup, "run", lambda *args, **kwargs: json.dumps(configuration).encode())
    deployment = backup.Deployment(tmp_path, None, None)
    assert deployment.media == tmp_path / "private" / "uploads"
    configuration["services"]["backend"]["volumes"][1]["type"] = "volume"
    with pytest.raises(backup.BackupError, match="bind-mounted"):
        backup.Deployment(tmp_path, None, None)


@pytest.fixture
def docker_deployment(tmp_path):
    if os.environ.get("BACKUP_TEST_DOCKER") != "1":
        pytest.skip("Set BACKUP_TEST_DOCKER=1 to run disposable Docker backup/restore integration.")
    project = "mywellbeing-backup-test-" + uuid4().hex[:12]
    results = tmp_path / "results"
    results.mkdir()
    configuration = {
        "services": {
            "database": {
                "image": "postgres:16-alpine",
                "environment": {"POSTGRES_HOST_AUTH_METHOD": "trust", "POSTGRES_DB": "backup_test"},
                "healthcheck": {
                    "test": ["CMD", "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "backup_test"],
                    "interval": "1s", "timeout": "3s", "retries": 60,
                },
                "networks": ["isolated"],
            },
            "backend": {
                "image": "postgres:16-alpine", "entrypoint": ["sleep", "infinity"],
                "stop_signal": "SIGKILL",
                "volumes": [f"{results}:/app/results"], "networks": ["isolated"],
                "environment": {"MEDIA_STORAGE_DIR": "/app/results/media"},
            },
            "frontend": {
                "image": "postgres:16-alpine", "entrypoint": ["sleep", "infinity"], "networks": ["isolated"],
                "stop_signal": "SIGKILL",
            },
        },
        "networks": {"isolated": {"internal": True}},
    }
    # Explicit POSTGRES_USER is also used by the same container-side commands as production.
    configuration["services"]["database"]["environment"]["POSTGRES_USER"] = "postgres"
    compose_file = tmp_path / "compose.json"
    compose_file.write_text(json.dumps(configuration))
    deployment = backup.Deployment(tmp_path, compose_file, project)
    try:
        deployment.compose("up", "-d", "--wait", "--wait-timeout", "90")
        yield deployment
    finally:
        deployment.compose("down", "--volumes", "--remove-orphans")


def test_real_postgresql_backup_drill_and_empty_target_restore(docker_deployment, tmp_path):
    deployment = docker_deployment
    migration_environment = dict(os.environ, DB_PASSWORD="unused-offline-test")
    migrations = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"], cwd=backup.ROOT,
        env=migration_environment, capture_output=True, check=True,
    )
    deployment.database(backup.PSQL, text_input=migrations.stdout.decode())
    media = deployment.media
    assert media is not None
    (media / "33333333-3333-3333-3333-333333333333").mkdir(parents=True)
    payload = b"Disposable research media fixture\x00\x01"
    storage_key = "33333333-3333-3333-3333-333333333333/source_voice.webm"
    (media / storage_key).write_bytes(payload)
    deployment.database(backup.PSQL, text_input=f"""
        INSERT INTO users (id,email,password_hash,is_admin) VALUES
          ('11111111-1111-1111-1111-111111111111','fixture@example.test','fixture-password-hash',true);
        INSERT INTO auth_sessions (id,user_id,token_hash,expires_at) VALUES
          ('22222222-2222-2222-2222-222222222222','11111111-1111-1111-1111-111111111111','fixture-token-hash',now()+interval '1 day');
        INSERT INTO wellbeing_sessions (id,user_id,session_type,conversation,input_data,result_data) VALUES
          ('33333333-3333-3333-3333-333333333333','11111111-1111-1111-1111-111111111111',
          'voice_assessment','[{{"user":"fixture reflection","reply":"fixture reply"}}]','{{"fixture":true}}','{{"score":42}}');
        INSERT INTO reports (id,session_id,user_id,content) VALUES
          ('44444444-4444-4444-4444-444444444444','33333333-3333-3333-3333-333333333333',
          '11111111-1111-1111-1111-111111111111','{{"fixture_report":"preserve"}}');
        INSERT INTO media_artifacts (id,session_id,user_id,media_role,content_type,storage_key,size_bytes,sha256) VALUES
          ('55555555-5555-5555-5555-555555555555','33333333-3333-3333-3333-333333333333',
          '11111111-1111-1111-1111-111111111111','source_voice','audio/webm',
          '{storage_key}',{len(payload)},'{hashlib.sha256(payload).hexdigest()}');
        INSERT INTO admin_account_operations (id,actor_id,action,created_count,skipped_count,invalid_count) VALUES
          ('66666666-6666-6666-6666-666666666666','11111111-1111-1111-1111-111111111111','import',1,0,0);
    """)
    original_state = backup.database_state(deployment.sql)
    output = tmp_path / "backups"
    # Exercise the actual CLI, including its restrictive umask and deployment lock.
    command = [
        sys.executable, str(backup.ROOT / "scripts" / "backup.py"),
        "--project-directory", str(tmp_path), "--compose-file", str(tmp_path / "compose.json"),
        "--project-name", deployment.command[-1],
    ]
    result = subprocess.run(command + ["backup", "--output", str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    saved = next(output.glob("backup-*"))
    assert stat.S_IMODE(saved.stat().st_mode) == 0o700
    for path in saved.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert {"backend", "frontend"}.issubset(deployment.running())
    assert backup.load_backup(saved)["database_state"] == original_state
    backup.run(command + ["verify", str(saved), "--scratch", str(tmp_path / "scratch")])
    assert not list((tmp_path / "scratch").iterdir())
    # The disposable drill must leave the source DB and login session untouched.
    assert backup.database_state(deployment.sql) == original_state
    assert deployment.sql("SELECT to_json(count(*)) FROM auth_sessions WHERE revoked_at IS NULL;") == 1
    with pytest.raises(backup.BackupError, match="Stop backend"):
        backup.restore_backup(deployment, saved, tmp_path / "scratch")
    deployment.compose("stop", "backend", "frontend")
    with pytest.raises(backup.BackupError, match="EMPTY"):
        backup.restore_backup(deployment, saved, tmp_path / "scratch")
    # Clear ONLY the disposable test schema/media, never any configured real deployment.
    deployment.database(backup.PSQL, text_input="DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    (media / storage_key).unlink()
    (media / storage_key).parent.rmdir()
    backup.run(command + ["restore", str(saved), "--scratch", str(tmp_path / "scratch"), "--confirm-empty-target"])
    assert backup.database_state(deployment.sql) == original_state
    assert (media / storage_key).read_bytes() == payload
    assert deployment.sql("SELECT to_json(email) FROM users;") == "fixture@example.test"
    assert deployment.sql("SELECT to_json(password_hash) FROM users;") == "fixture-password-hash"
    assert deployment.sql("SELECT to_json(is_admin) FROM users;") is True
    assert deployment.sql("SELECT conversation FROM wellbeing_sessions;") == [{"user": "fixture reflection", "reply": "fixture reply"}]
    assert deployment.sql("SELECT content FROM reports;") == {"fixture_report": "preserve"}
    assert deployment.sql("SELECT to_json(count(*)) FROM auth_sessions WHERE revoked_at IS NULL;") == 0
    assert not {"backend", "frontend"}.intersection(deployment.running())
    # Even a readable archive with a matching archive checksum must match DB media metadata.
    (media / storage_key).write_bytes(b"wrong media content")
    backup.pack_media(media, saved / "media.tar.gz")
    content = json.loads((saved / "manifest.json").read_text())
    content["sha256"]["media.tar.gz"] = backup.digest(saved / "media.tar.gz")
    (saved / "manifest.json").write_text(json.dumps(content))
    with pytest.raises(backup.BackupError, match="SHA-256"):
        backup.verify_backup(deployment, saved, tmp_path / "scratch")
    (media / storage_key).write_bytes(payload)
    # Corruption fails before any Docker restore is attempted.
    (saved / "database.dump").write_bytes(b"corrupted")
    with pytest.raises(backup.BackupError, match="SHA-256"):
        backup.verify_backup(deployment, saved, tmp_path / "scratch")
