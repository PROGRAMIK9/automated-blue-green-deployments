import httpx

from app.loadgen import compute_stats, make_client, probe
from app.models import RequestResult

URL = "http://127.0.0.1:30080/"


def test_loadgen_client_disables_keepalive():
    client = make_client()

    pool = client._transport._pool  # httpx -> httpcore connection pool
    assert pool._max_keepalive_connections == 0
    assert client.headers["Connection"] == "close"
    assert client.timeout.read == 1.0


def mock_client(handler) -> httpx.AsyncClient:
    return make_client(transport=httpx.MockTransport(handler))


async def test_probe_ok_parses_body():
    body = {"version": "v2", "slot": "green", "pod": "app-green-1", "node": "w1", "served": 3}
    client = mock_client(lambda request: httpx.Response(200, json=body))

    result = await probe(client, URL)

    assert result.ok is True
    assert result.status == 200
    assert (result.slot, result.version, result.pod) == ("green", "v2", "app-green-1")
    assert result.error is None
    assert result.latency_ms >= 0


async def test_probe_500_keeps_pod_identity():
    body = {"error": "failing", "version": "v3", "slot": "blue", "pod": "app-blue-9"}
    client = mock_client(lambda request: httpx.Response(500, json=body))

    result = await probe(client, URL)

    assert result.ok is False
    assert result.status == 500
    assert result.error == "http 500"
    assert (result.slot, result.pod) == ("blue", "app-blue-9")


async def test_probe_non_json_body():
    client = mock_client(lambda request: httpx.Response(502, text="Bad Gateway"))

    result = await probe(client, URL)

    assert result.ok is False
    assert result.error == "http 502"
    assert result.pod is None


async def test_probe_connect_error_refused():
    def refuse(request):
        raise httpx.ConnectError("connection refused")

    result = await probe(mock_client(refuse), URL)

    assert result.ok is False
    assert result.status is None
    assert result.error == "refused"


async def test_probe_timeout():
    def slow(request):
        raise httpx.ReadTimeout("timed out")

    result = await probe(mock_client(slow), URL)

    assert result.error == "timeout"


def result(ok=True, slot="blue", ts=100.0):
    return RequestResult(ts=ts, ok=ok, status=200 if ok else None, slot=slot if ok else None,
                         version="v1", pod="p", latency_ms=5.0, error=None if ok else "refused")


def test_compute_stats():
    results = [result() for _ in range(8)] + [result(ok=False) for _ in range(2)]

    stats = compute_stats(results, window_s=1.0)

    assert stats.rps == 10.0
    assert stats.success_pct == 80.0
    assert stats.by_slot == {"blue": 8, "green": 0, "error": 2}


def test_compute_stats_empty():
    stats = compute_stats([], window_s=1.0)

    assert stats.rps == 0.0
    assert stats.by_slot == {"blue": 0, "green": 0, "error": 0}
