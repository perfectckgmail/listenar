"""Tests for the guards that keep a foreign page out of the local backend."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.utils.request_guards import LoopbackHostMiddleware, OriginGuardMiddleware

ALLOWED_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:17493", "tauri://localhost"}


def _app():
    app = FastAPI()
    app.add_middleware(OriginGuardMiddleware, allowed_origins=set(ALLOWED_ORIGINS))
    app.add_middleware(LoopbackHostMiddleware)

    @app.get("/read")
    async def read():
        return {"ok": True}

    @app.post("/write")
    async def write():
        return {"ok": True}

    return app


def _client(address="127.0.0.1"):
    """A client that speaks to the loopback names the app serves, from *address*."""
    return TestClient(_app(), base_url="http://127.0.0.1:17493", client=(address, 50000))


class TestLoopbackHostGuard:
    def test_a_rebound_domain_is_refused(self):
        response = _client().post("/write", headers={"Host": "evil.example:17493"})

        assert response.status_code == 400

    def test_the_loopback_names_are_accepted(self):
        for host in ("127.0.0.1:17493", "localhost:17493", "[::1]:17493", "tauri.localhost"):
            response = _client().post("/write", headers={"Host": host})
            assert response.status_code == 200, host

    def test_a_request_from_the_network_keeps_its_host(self):
        response = _client("192.168.1.20").post("/write", headers={"Host": "gpu-box.local:17493"})

        assert response.status_code == 200


class TestOriginGuard:
    def test_a_foreign_origin_cannot_write(self):
        response = _client().post("/write", headers={"Origin": "http://evil.example"})

        assert response.status_code == 403

    def test_a_known_origin_can_write(self):
        for origin in ALLOWED_ORIGINS:
            response = _client().post("/write", headers={"Origin": origin})
            assert response.status_code == 200, origin

    def test_a_client_without_an_origin_can_write(self):
        response = _client().post("/write")

        assert response.status_code == 200

    def test_a_foreign_origin_may_still_read(self):
        response = _client().get("/read", headers={"Origin": "http://evil.example"})

        assert response.status_code == 200
