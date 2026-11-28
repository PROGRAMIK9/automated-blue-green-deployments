import pytest
from fastapi.testclient import TestClient

from main import Settings, create_app


def make_client(**overrides) -> TestClient:
    settings = Settings(latency_ms=(0, 0), **overrides)
    return TestClient(create_app(settings))


def test_root_reports_identity():
    client = make_client(version="v2", slot="green", pod="p1", node="n1")

    first = client.get("/")
    second = client.get("/")

    assert first.status_code == 200
    body = first.json()
    assert body["version"] == "v2"
    assert body["slot"] == "green"
    assert body["pod"] == "p1"
    assert body["node"] == "n1"
    assert body["served"] == 1
    assert second.json()["served"] == 2


def test_health_and_ready_ok():
    client = make_client()

    assert client.get("/healthz").status_code == 200
    assert client.get("/ready").status_code == 200


def test_smoke_fail_root_500_but_ready_200():
    client = make_client(version="v3", pod="p9", smoke_fail=True)

    root = client.get("/")

    assert root.status_code == 500
    body = root.json()
    assert body["version"] == "v3"
    assert body["pod"] == "p9"
    assert body["error"]
    assert client.get("/ready").status_code == 200


def test_fail_after_requests():
    client = make_client(fail_after_requests=2)

    codes = [client.get("/").status_code for _ in range(4)]

    assert codes == [200, 200, 500, 500]


def test_probes_do_not_count():
    client = make_client(fail_after_requests=1)

    for _ in range(5):
        client.get("/ready")
        client.get("/healthz")

    assert client.get("/").status_code == 200


def test_smoke_header_not_counted():
    client = make_client(fail_after_requests=1)
    smoke = {"X-Bluegreen-Smoke": "1"}

    smoke_codes = [client.get("/", headers=smoke).status_code for _ in range(3)]

    assert smoke_codes == [200, 200, 200]
    assert client.get("/").status_code == 200
    assert client.get("/").status_code == 500


def test_crash_on_start_exits():
    with pytest.raises(SystemExit) as exc:
        create_app(Settings(crash_on_start=True))

    assert exc.value.code == 1


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "v3")
    monkeypatch.setenv("SLOT", "blue")
    monkeypatch.setenv("FAIL_AFTER_REQUESTS", "5")
    monkeypatch.setenv("SMOKE_FAIL", "true")
    monkeypatch.setenv("CRASH_ON_START", "no")

    settings = Settings.from_env()

    assert settings.version == "v3"
    assert settings.slot == "blue"
    assert settings.fail_after_requests == 5
    assert settings.smoke_fail is True
    assert settings.crash_on_start is False


@pytest.mark.parametrize("raw", ["true", "1", "yes", "TRUE"])
def test_settings_bool_truthy_values(monkeypatch, raw):
    monkeypatch.setenv("SMOKE_FAIL", raw)

    assert Settings.from_env().smoke_fail is True
