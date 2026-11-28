"""Exercise a clean, key-free Compose runtime using synthetic data."""

import json
import subprocess
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

ORIGIN = "http://localhost:3000"


class Browser:
    def __init__(self) -> None:
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.csrf: str | None = None

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, **fields):
        return self._request("POST", path, fields)

    def _request(self, method: str, path: str, fields: dict | None = None):
        headers = {"Origin": ORIGIN}
        content = None
        if fields is not None:
            headers["Content-Type"] = "application/json"
            content = json.dumps({"request_id": str(uuid4()), **fields}).encode()
        if self.csrf is not None:
            headers["X-CSRF-Token"] = self.csrf
        request = Request(f"{ORIGIN}/api/v1{path}", data=content, headers=headers, method=method)
        with self.opener.open(request, timeout=10) as response:
            return json.load(response)["data"]


def main() -> None:
    browser = Browser()
    data = browser.post("/sessions")
    browser.csrf = data["csrf_token"]
    assert data["active_actor"]["actor_id"] == "volunteer-1"
    assert not any(data["provider_capabilities"].values())
    assert len(browser.get("/sources")) == 5
    before = browser.post("/sessions/actor", actor_id="coordinator")
    assert before["active_actor"]["actor_id"] == "coordinator"

    subprocess.run(["docker", "compose", "restart", "app"], check=True)
    subprocess.run(
        ["docker", "compose", "up", "-d", "--wait", "--wait-timeout", "90", "app"], check=True
    )
    assert browser.post("/sessions") == before
    assert len(browser.get("/sources")) == 5
    print("Session actor, CSRF token, and source catalog survived Compose restart.")


if __name__ == "__main__":
    main()
