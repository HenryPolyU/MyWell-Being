from app.main import logger


def test_logger_is_configured(caplog):
    with caplog.at_level("INFO", logger="mywellbeing"):
        logger.info("pipeline-step-test")

    assert "pipeline-step-test" in caplog.text
