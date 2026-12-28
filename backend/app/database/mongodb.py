import logging
import time
from typing import Any, Optional

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

from app.config import Settings
from app.database.collections import ALL_COLLECTIONS, COLLECTION_INDEXES
from app.monitoring.metrics import (
    DB_CONNECTED_GAUGE,
    DB_ERRORS_TOTAL,
    DB_OPERATION_DURATION_SECONDS,
)

logger = logging.getLogger(__name__)


class MongoDBManager:
    """Manages MongoDB Atlas connection lifecycle, validation, and indexes."""

    def __init__(self) -> None:
        self.client: Optional[MongoClient] = None
        self.db: Optional[Database] = None
        self.connected: bool = False
        self.last_error: Optional[str] = None

    def connect(self, settings: Settings) -> bool:
        """Connect to MongoDB, validate connectivity, and initialize indexes."""
        uri = settings.mongodb_uri.strip()
        if not uri or "your_user:your_password" in uri or "<username>" in uri:
            self.connected = False
            self.last_error = "MONGODB_URI is not configured."
            DB_CONNECTED_GAUGE.set(0)
            logger.warning("MongoDB connection skipped: %s", self.last_error)
            return False

        if not uri.startswith(("mongodb://", "mongodb+srv://")):
            self.connected = False
            self.last_error = "MONGODB_URI is invalid."
            DB_CONNECTED_GAUGE.set(0)
            logger.error("MongoDB connection skipped: %s", self.last_error)
            return False

        start = time.perf_counter()
        try:
            self.client = MongoClient(
                uri,
                serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
                tz_aware=True,
            )
            self.client.admin.command("ping")
            self.db = self.client[settings.mongodb_database]
            self.db.command("ping")
            self.ensure_collections_and_indexes()
            self.connected = True
            self.last_error = None
            DB_CONNECTED_GAUGE.set(1)
            logger.info("Connected to MongoDB database '%s'.", settings.mongodb_database)
            return True
        except PyMongoError as exc:
            DB_ERRORS_TOTAL.labels(operation="connect").inc()
            self.connected = False
            if isinstance(exc, ConfigurationError):
                self.last_error = "MongoDB URI configuration is invalid."
            elif isinstance(exc, ServerSelectionTimeoutError):
                self.last_error = "MongoDB server selection timed out."
            elif isinstance(exc, OperationFailure):
                self.last_error = "MongoDB authentication or database operation failed."
            else:
                self.last_error = "MongoDB connection failed."
            self.db = None
            if self.client is not None:
                self.client.close()
                self.client = None
            DB_CONNECTED_GAUGE.set(0)
            logger.error("Failed to connect to MongoDB: %s", type(exc).__name__)
            return False
        finally:
            DB_OPERATION_DURATION_SECONDS.labels(operation="connect").observe(
                time.perf_counter() - start
            )

    def ensure_collections_and_indexes(self) -> None:
        """Create required collections (if absent) and apply indexes."""
        if self.db is None:
            return
        existing = set(self.db.list_collection_names())
        for name in ALL_COLLECTIONS:
            if name not in existing:
                try:
                    self.db.create_collection(name)
                except PyMongoError:
                    # Collection may already exist in concurrent startup
                    pass
            indexes = COLLECTION_INDEXES.get(name, [])
            if indexes:
                self.db[name].create_indexes(indexes)

    def ping(self) -> dict[str, Any]:
        """Check live MongoDB connectivity without exposing credentials."""
        if self.client is None or self.db is None:
            DB_CONNECTED_GAUGE.set(0)
            return {
                "status": "disconnected",
                "detail": self.last_error or "MongoDB client not initialized.",
            }
        start = time.perf_counter()
        try:
            self.client.admin.command("ping")
            self.connected = True
            self.last_error = None
            DB_CONNECTED_GAUGE.set(1)
            return {"status": "connected", "database": self.db.name}
        except PyMongoError as exc:
            DB_ERRORS_TOTAL.labels(operation="ping").inc()
            self.connected = False
            self.last_error = type(exc).__name__
            DB_CONNECTED_GAUGE.set(0)
            return {"status": "disconnected", "detail": self.last_error}
        finally:
            DB_OPERATION_DURATION_SECONDS.labels(operation="ping").observe(
                time.perf_counter() - start
            )

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
            logger.info("MongoDB connection closed.")
        self.client = None
        self.db = None
        self.connected = False
        DB_CONNECTED_GAUGE.set(0)


mongodb_manager = MongoDBManager()
