from sqlalchemy import create_engine, inspect

from app.models import Base


def test_schema_creates_expected_tables_and_user_ownership_keys() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        inspector = inspect(engine)

        assert set(inspector.get_table_names()) == {
            "admin_account_operations",
            "auth_sessions",
            "emotion_entries",
            "media_artifacts",
            "reports",
            "users",
            "user_memory_items",
            "wellbeing_sessions",
        }

        auth_session_fks = inspector.get_foreign_keys("auth_sessions")
        assert any(fk["referred_table"] == "users" for fk in auth_session_fks)

        report_fks = inspector.get_foreign_keys("reports")
        owner_fk = next(fk for fk in report_fks if fk["name"] == "fk_reports_session_owner")
        assert owner_fk["constrained_columns"] == ["session_id", "user_id"]
        assert owner_fk["referred_columns"] == ["id", "user_id"]

        media_fks = inspector.get_foreign_keys("media_artifacts")
        media_owner_fk = next(fk for fk in media_fks if fk["name"] == "fk_media_artifacts_session_owner")
        assert media_owner_fk["constrained_columns"] == ["session_id", "user_id"]
        assert media_owner_fk["referred_columns"] == ["id", "user_id"]

        memory_fks = inspector.get_foreign_keys("user_memory_items")
        memory_owner_fk = next(fk for fk in memory_fks if fk["referred_table"] == "users")
        assert memory_owner_fk["constrained_columns"] == ["user_id"]
        memory_source_fk = next(
            fk for fk in memory_fks if fk["name"] == "fk_user_memory_items_source_owner"
        )
        assert memory_source_fk["constrained_columns"] == ["source_session_id", "user_id"]
        assert memory_source_fk["referred_columns"] == ["id", "user_id"]

        emotion_fks = inspector.get_foreign_keys("emotion_entries")
        emotion_owner_fk = next(fk for fk in emotion_fks if fk["referred_table"] == "users")
        assert emotion_owner_fk["constrained_columns"] == ["user_id"]
        assert emotion_owner_fk["referred_columns"] == ["id"]
    finally:
        engine.dispose()