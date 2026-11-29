"""Check the local runtime using its configured HTTP authority."""

from os import environ
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener


def main() -> None:
    origin = environ.get("JALRELAY_ORIGIN", "http://localhost:3000")
    request = Request("http://127.0.0.1:3000/healthz", headers={"Host": urlsplit(origin).netloc})
    with build_opener(ProxyHandler({})).open(request, timeout=2) as response:
        if response.status != 200:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
