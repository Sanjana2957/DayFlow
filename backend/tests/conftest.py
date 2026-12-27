import pytest

from app.database.mongodb import mongodb_manager
from app.monitoring.metrics import DB_CONNECTED_GAUGE


@pytest.fixture(autouse=True)
def isolate_mongodb_for_unit_tests(request, monkeypatch) -> None:
    if request.node.get_closest_marker("requires_mongodb"):
        return

    def disable_mongodb(_settings) -> bool:
        mongodb_manager.client = None
        mongodb_manager.db = None
        mongodb_manager.connected = False
        mongodb_manager.last_error = "MongoDB access disabled for unit tests."
        DB_CONNECTED_GAUGE.set(0)
        return False

    monkeypatch.setattr(mongodb_manager, "connect", disable_mongodb)
