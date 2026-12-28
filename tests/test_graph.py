import httpx
import pytest

from app.core import graph


def meta_answers(monkeypatch, status, error):
    def request(method, url, **kwargs):
        return httpx.Response(
            status, json={"error": error}, request=httpx.Request(method, url)
        )

    monkeypatch.setattr(httpx, "request", request)


def test_permission_error_is_flagged(monkeypatch):
    meta_answers(monkeypatch, 403, {"message": "Missing permission", "code": 200})
    with pytest.raises(graph.GraphError) as failure:
        graph.get("me", "token")
    assert failure.value.missing_permission


@pytest.mark.parametrize("subcode", [2018278, 2534022])
def test_closed_window_is_not_a_permission_error(monkeypatch, subcode):
    error = {"message": "Outside of window", "code": 10, "error_subcode": subcode}
    meta_answers(monkeypatch, 400, error)
    with pytest.raises(graph.GraphError) as failure:
        graph.post("1/messages", "token", json={})
    assert not failure.value.missing_permission
    assert str(failure.value) == "Outside of window"


def test_network_error_hides_the_url(monkeypatch):
    def request(method, url, **kwargs):
        raise httpx.ConnectError(f"cannot reach {url}?access_token=secret")

    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(graph.GraphError) as failure:
        graph.get("me", "token")
    assert str(failure.value) == "ConnectError"
