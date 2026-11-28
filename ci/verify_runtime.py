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

    def patch(self, path: str, **fields):
        return self._request("PATCH", path, fields)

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
    draft = browser.post("/reports", language="en")
    path = f"/reports/{draft['report_id']}"
    complete = browser.patch(
        path,
        expected_version=draft["version"],
        fields={
            "source_id": "school-tap-east",
            "sample_id": "0072",
            "collected_at": "2026-01-01T12:00:00Z",
            "observed_at": "2026-01-01T13:00:00Z",
            "appearance": "unclear",
        },
    )
    confirmation = browser.post(
        f"{path}/confirmation", expected_version=complete["version"], language="en"
    )
    receipt = browser.post(
        f"{path}/submit",
        expected_version=confirmation["report_version"],
        token=confirmation["token"],
        confirmation_method="button",
    )
    assert receipt["submission_round"] == 1
    submitted = browser.get(path)["report"]
    before = browser.post("/sessions/actor", actor_id="coordinator")
    assert before["active_actor"]["actor_id"] == "coordinator"
    accepted = browser.post(
        f"{path}/review", expected_version=submitted["version"], action="accept"
    )
    assert accepted["state"] == "accepted"
    report_before = browser.get(path)

    subprocess.run(["docker", "compose", "restart", "app"], check=True)
    subprocess.run(
        ["docker", "compose", "up", "-d", "--wait", "--wait-timeout", "90", "app"], check=True
    )
    assert browser.post("/sessions") == before
    assert len(browser.get("/sources")) == 5
    assert browser.get(path) == report_before
    subprocess.run(
        [
            "docker",
            "compose",
            "up",
            "-d",
            "--force-recreate",
            "--wait",
            "--wait-timeout",
            "90",
            "app",
        ],
        check=True,
    )
    assert browser.post("/sessions") == before
    assert browser.get(path) == report_before
    browser.post("/sessions/actor", actor_id="volunteer-1")
    found = browser.post("/lookup", sample_id="0072", language="en")
    assert found["kind"] == "one"
    assert found["matches"] == [accepted]
    print("Key-free typed report, review, restart, recreation, and volunteer lookup passed.")


if __name__ == "__main__":
    main()
