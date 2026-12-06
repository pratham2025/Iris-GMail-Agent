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
        attachments_dir=tmp_path / "attachments",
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
            json={
                "ollama_model": "llama3.2:3b",
                "sync_interval_hours": 4.0,
                "critical_threshold": 88,
                "toast_only_on_critical": True,
                "headless_scrape": False,
            },
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["ollama"]["active_model"] == "llama3.2:3b"
        assert patch_resp.json()["sync_interval_hours"] == 4.0
        assert patch_resp.json()["settings"]["critical_threshold"] == 88
        assert patch_resp.json()["settings"]["toast_only_on_critical"] is True
        assert patch_resp.json()["settings"]["headless_scrape"] is False

        fb_list = client.get("/api/feedback")
        assert fb_list.status_code == 200
        fb_clear = client.delete("/api/feedback")
        assert fb_clear.status_code == 200

        toast_resp = client.post("/api/notifications/test")
        assert toast_resp.status_code == 200

        # Verify local attachment serving endpoint
        att_file = settings.attachments_dir / "mock_001_billing_alert" / "usage_report.pdf"
        att_file.parent.mkdir(parents=True, exist_ok=True)
        att_file.write_bytes(b"%PDF-1.4 fake-pdf-bytes")
        app.state.repo.backfill_email_html(
            "mock_001_billing_alert",
            body_html="",
            attachments=[
                {
                    "name": "usage_report.pdf",
                    "size": "142 KB",
                    "mime_type": "application/pdf",
                    "local_path": "mock_001_billing_alert/usage_report.pdf",
                }
            ],
        )
        billing_rows = client.get("/api/emails?search=usage").json()["emails"]
        billing_id = billing_rows[0]["id"]
        att_resp = client.get(f"/api/emails/{billing_id}/attachments/0")
        assert att_resp.status_code == 200
        assert att_resp.content == b"%PDF-1.4 fake-pdf-bytes"
        assert "inline" in att_resp.headers.get("content-disposition", "")

        dl_resp = client.get(f"/api/emails/{billing_id}/attachments/0?download=1")
        assert dl_resp.status_code == 200
        assert "attachment" in dl_resp.headers.get("content-disposition", "")
