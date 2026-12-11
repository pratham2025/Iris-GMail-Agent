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
        tts_dir=tmp_path / "tts",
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


def test_tts_endpoint_streams_mp3_and_handles_failures(tmp_path: Path, monkeypatch) -> None:
    import sys
    import types

    class FakeCommunicate:
        def __init__(self, *, text: str, voice: str, rate: str) -> None:
            self.text = text
            self.voice = voice
            self.rate = rate

        async def stream(self):
            yield {"type": "audio", "data": b"ID3-fake-mp3-bytes"}

    fake_mod = types.SimpleNamespace(Communicate=FakeCommunicate)
    monkeypatch.setitem(sys.modules, "edge_tts", fake_mod)

    settings = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "tts.db",
        browser_profile_dir=tmp_path / "profile",
        attachments_dir=tmp_path / "attachments",
        tts_dir=tmp_path / "tts",
        ingestor_mode="mock",
        ollama_base_url="http://127.0.0.1:19999",
        enable_toast_notifications=False,
    )
    app = create_app(settings, enable_scheduler=False)
    with TestClient(app) as client:
        resp = client.post(
            "/api/tts",
            json={"text": "Good evening Bosco!", "voice": "af_heart"},
        )
        assert resp.status_code == 200
        assert resp.headers.get("content-type", "").startswith("audio/mpeg")
        assert resp.content == b"ID3-fake-mp3-bytes"

        # Empty text rejected with 422
        bad = client.post("/api/tts", json={"text": ""})
        assert bad.status_code == 422


def test_tts_endpoint_prefers_kokoro_wav_when_ready(tmp_path: Path, monkeypatch) -> None:
    import app.api.routes as routes_mod

    tts_dir = tmp_path / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)
    (tts_dir / "kokoro-v1.0.onnx").write_bytes(b"x" * 2048)
    (tts_dir / "voices-v1.0.bin").write_bytes(b"x" * 2048)

    captured: dict[str, str] = {}

    def fake_synth(*, tts_dir: Path, text: str, voice: str, speed: float = 1.04) -> bytes:
        captured["voice"] = voice
        captured["text"] = text
        return b"RIFFfakewav"

    monkeypatch.setattr(routes_mod, "synthesize_kokoro_wav", fake_synth)

    settings = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "tts_kokoro.db",
        browser_profile_dir=tmp_path / "profile",
        attachments_dir=tmp_path / "attachments",
        tts_dir=tts_dir,
        ingestor_mode="mock",
        enable_toast_notifications=False,
    )
    app = create_app(settings, enable_scheduler=False)
    with TestClient(app) as client:
        resp = client.post(
            "/api/tts",
            json={"text": "Good morning Bosco!", "voice": "af_bella"},
        )
        assert resp.status_code == 200
        assert resp.headers.get("content-type", "").startswith("audio/wav")
        assert resp.content == b"RIFFfakewav"
        assert captured == {"voice": "af_bella", "text": "Good morning Bosco!"}


def test_companion_briefing_and_ask_use_qwen_and_cache(tmp_path: Path, monkeypatch) -> None:
    import app.api.routes as routes_mod
    from app.pipeline.ollama_client import CompanionAnswer, CompanionBriefing

    calls = {"briefing": 0, "ask": 0}

    class FakeCompanionOllama:
        async def generate_companion_briefing(
            self,
            *,
            user_name: str,
            time_of_day: str,
            counts: dict,
            latest_emails: list[dict],
        ) -> CompanionBriefing:
            calls["briefing"] += 1
            return CompanionBriefing(
                spoken_greeting=f"Good afternoon {user_name}! Everything looks smooth.",
                spoken_summary="Your top message is the cloud invoice ready for review.",
            )

        async def answer_companion_question(
            self,
            *,
            user_name: str,
            question: str,
            matching_emails: list[dict],
        ) -> CompanionAnswer:
            calls["ask"] += 1
            first_id = matching_emails[0]["id"] if matching_emails else 0
            return CompanionAnswer(
                answer=f"{user_name}, your AWS invoice email arrived today.",
                referenced_email_ids=[first_id] if first_id else [],
            )

    monkeypatch.setattr(routes_mod, "_build_ollama_for_request", lambda _req: FakeCompanionOllama())

    settings = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "companion.db",
        browser_profile_dir=tmp_path / "profile",
        attachments_dir=tmp_path / "attachments",
        tts_dir=tmp_path / "tts",
        ingestor_mode="mock",
        ollama_base_url="http://127.0.0.1:19999",
        enable_toast_notifications=False,
    )
    app = create_app(settings, enable_scheduler=False)
    with TestClient(app) as client:
        assert client.post("/api/sync/trigger").status_code == 200

        # Sync pre-warmed the cache with deterministic fallback because test Ollama is offline
        warmed = client.get("/api/companion/briefing?name=Bosco")
        assert warmed.status_code == 200
        assert warmed.json()["used_qwen"] is False
        assert calls["briefing"] == 0

        # Refresh regenerates via Qwen brain and overwrites the cache
        brief1 = client.get("/api/companion/briefing?name=Bosco&refresh=true")
        assert brief1.status_code == 200
        data1 = brief1.json()
        assert data1["used_qwen"] is True
        assert data1["spoken_greeting"].startswith("Good afternoon Bosco!")
        assert data1["kokoro_ready"] is False
        assert any(v["id"] == "af_heart" for v in data1["voices"])

        # Subsequent call hits cached Qwen briefing without calling Qwen again
        brief2 = client.get("/api/companion/briefing?name=Bosco")
        assert brief2.status_code == 200
        assert brief2.json()["used_qwen"] is True
        assert calls["briefing"] == 1

        ask_resp = client.post(
            "/api/companion/ask",
            json={"question": "invoice", "name": "Bosco"},
        )
        assert ask_resp.status_code == 200
        ask_data = ask_resp.json()
        assert ask_data["used_qwen"] is True
        assert "AWS invoice" in ask_data["answer"]
        assert calls["ask"] == 1
