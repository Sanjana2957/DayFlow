from datetime import datetime, timezone
from uuid import uuid4

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database.collections import ALL_COLLECTIONS
from app.database.mongodb import mongodb_manager
from app.main import app


@pytest.mark.requires_mongodb
def test_local_mongo_create_update_complete_restart_read_delete(monkeypatch) -> None:
    database_name = f"ai_planner_mongo_verify_{uuid4().hex[:10]}"
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
    monkeypatch.setenv("MONGODB_DATABASE", database_name)
    monkeypatch.setenv("JWT_SECRET_KEY", "local-mongo-verification-secret-key")
    get_settings.cache_clear()

    mongo_manager = mongodb_manager
    mongo_manager.close()

    email = f"mongo_verify_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword!1"

    try:
        with TestClient(app) as client:
            assert mongo_manager.connected is True
            ping = mongo_manager.ping()
            assert ping["status"] == "connected"
            assert ping["database"] == database_name
            assert set(ALL_COLLECTIONS).issubset(set(mongo_manager.db.list_collection_names()))
            task_index_names = {index["name"] for index in mongo_manager.db["tasks"].list_indexes()}
            assert "idx_tasks_user_status" in task_index_names
            assert "idx_tasks_user_created" in task_index_names

            registered = client.post(
                "/api/auth/register",
                json={
                    "full_name": "Mongo Persistence Test",
                    "email": email,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert registered.status_code == 201
            headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}

            created = client.post(
                "/api/tasks",
                headers=headers,
                json={
                    "title": "Temporary Mongo Persistence Task",
                    "description": "Created only for database verification.",
                    "category": "Personal",
                    "priority": "High",
                    "estimated_duration_minutes": 30,
                },
            )
            assert created.status_code == 201
            task = created.json()
            task_id = task["id"]

            stored_before_restart = mongo_manager.db["tasks"].find_one({"_id": ObjectId(task_id)})
            assert stored_before_restart is not None
            assert stored_before_restart["title"] == "Temporary Mongo Persistence Task"

            updated = client.patch(
                f"/api/tasks/{task_id}",
                headers=headers,
                json={
                    "title": "Temporary Mongo Persistence Task Updated",
                    "estimated_duration_minutes": 45,
                },
            )
            assert updated.status_code == 200
            assert updated.json()["title"] == "Temporary Mongo Persistence Task Updated"

            completed = client.patch(
                f"/api/tasks/{task_id}/complete",
                headers=headers,
            )
            assert completed.status_code == 200
            assert completed.json()["status"] == "Completed"

        # First TestClient lifespan closed the backend; reopen it and verify persistence.
        with TestClient(app) as client:
            assert mongo_manager.connected is True
            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            retrieved = client.get(f"/api/tasks/{task_id}", headers=headers)
            assert retrieved.status_code == 200
            assert retrieved.json()["title"] == "Temporary Mongo Persistence Task Updated"
            assert retrieved.json()["status"] == "Completed"
            assert retrieved.json()["estimated_duration_minutes"] == 45

            stored_after_restart = mongo_manager.db["tasks"].find_one({"_id": ObjectId(task_id)})
            assert stored_after_restart is not None
            assert stored_after_restart["status"] == "Completed"

            deleted = client.delete(f"/api/tasks/{task_id}", headers=headers)
            assert deleted.status_code == 204

    finally:
        if mongo_manager.db is not None:
            test_db = mongo_manager.db
            test_user = test_db["users"].find_one({"email": email})
            if test_user is not None:
                user_id = test_user["_id"]
                for collection_name in ALL_COLLECTIONS:
                    if collection_name != "users" and collection_name in test_db.list_collection_names():
                        test_db[collection_name].delete_many({"user_id": user_id})
                test_db["users"].delete_many({"email": email})
            mongo_manager.close()
            test_db.client.drop_database(database_name)
        get_settings.cache_clear()
