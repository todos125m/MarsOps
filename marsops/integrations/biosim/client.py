import httpx

from .exceptions import ProtocolError, ServerError, TransportError


class Client:
    def __init__(self, url="http://127.0.0.1:8009", *, timeout=10, transport=None):
        self.url = url.rstrip("/")
        if not self.url.startswith(("http://", "https://")):
            raise ValueError("Expected http(s) URL")
        self.http = httpx.Client(
            base_url=self.url + "/api/simulation/",
            timeout=timeout,
            transport=transport,
            trust_env=False,
        )

    def request(self, method, path="", body=None):
        kwargs = {}
        if isinstance(body, bytes):
            kwargs = {"content": body, "headers": {"Content-Type": "application/xml"}}
        elif body is not None:
            kwargs = {"json": body}
        try:
            r = self.http.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            raise TransportError(str(error)) from error
        if not r.is_success:
            raise ServerError(r.status_code, r.text[:300])
        try:
            return r.json()
        except ValueError as exc:
            raise ProtocolError("Invalid JSON response") from exc

    def close(self):
        self.http.close()
