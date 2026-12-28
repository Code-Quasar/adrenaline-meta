import httpx

from app.core.config import settings


class GraphError(Exception):
    def __init__(self, message: str, code: int | None = None, subcode: int | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode

    @property
    def missing_permission(self) -> bool:
        # 2018278 and 2534022 are Messenger's reply window errors, not permission ones.
        if self.subcode in (2018278, 2534022):
            return False
        return self.code is not None and (self.code == 10 or 200 <= self.code <= 299)


def _request(method: str, path_or_url: str, token: str | None, params=None, json=None) -> dict:
    url = path_or_url
    if not url.startswith("http"):
        url = f"https://graph.facebook.com/{settings.meta_graph_api_version}/{path_or_url}"
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = httpx.request(
            method, url, headers=headers, params=params, json=json, timeout=30
        )
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise GraphError(type(error).__name__) from None
    if response.is_error:
        print(f"Meta request failed: {body}")
        error = body.get("error", {})
        message = error.get("message") or f"HTTP {response.status_code}"
        code, subcode = error.get("code"), error.get("error_subcode")
        raise GraphError(message, code, subcode) from None
    return body


def get(path_or_url: str, token: str | None = None, params: dict | None = None) -> dict:
    return _request("GET", path_or_url, token, params=params)


def post(path: str, token: str, params: dict | None = None, json: dict | None = None) -> dict:
    return _request("POST", path, token, params=params, json=json)


def get_all(path: str, token: str, params: dict) -> list[dict]:
    items = []
    while path:
        body = get(path, token, params)
        items.extend(body["data"])
        # The next URL already carries the query parameters.
        path, params = body.get("paging", {}).get("next"), None
    return items
