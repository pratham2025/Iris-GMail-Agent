"""FastAPI REST endpoint tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_api_endpoints_end_to_end(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "api.db",
        browser_profile_dir=tmp_path / "profile",
        ingestor_mode="mock",
        ollama_base_url="http://127.0.0.1:19999",  # triggers deterministic Stage 1 fallback cleanly
        enable_toast_notifications=False,
    )
    app = create_app(settings, enable_scheduler=False)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["ollama"]["active_model"] == "qwen3.5:4b"

        sync_resp = client.post("/api/sync/trigger")
        assert sync_resp.status_code == 200
        assert sync_resp.json()["status"] == "completed"
        assert sync_resp.json()["new_processed"] == 5

        digests = client.get("/api/digests")
        assert digests.status_code == 200
        assert len(digests.json()["digests"]) == 1

        emails = client.get("/api/emails")
        assert emails.status_code == 200
        first_id = emails.json()["emails"][0]["id"]

        save_resp = client.post(f"/api/emails/{first_id}/save", json={"is_saved": True})
        assert save_resp.status_code == 200
        assert save_resp.json()["email"]["is_saved"] is True

        rule_resp = client.post(
            "/api/rules",
            json={
                "rule_type": "vip_domain",
                "pattern": "anthropic.com",
                "score_delta": 35,
                "description": "Anthropic VIP",
            },
        )
        assert rule_resp.status_code == 200
        rule_id = rule_resp.json()["rule"]["id"]

        del_resp = client.delete(f"/api/rules/{rule_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True

        patch_resp = client.patch(
            "/api/settings",
            json={"ollama_model": "llama3.2:3b", "sync_interval_hours": 4.0},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["ollama"]["active_model"] == "llama3.2:3b"
        assert patch_resp.json()["sync_interval_hours"] == 4.0
