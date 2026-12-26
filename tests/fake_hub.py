import json
import threading
from collections.abc import Callable, Sequence

import httpx2

ACCOUNT_NAME = "someone"
VALID_TOKEN = "hf_valid"
GATED_REPOSITORY = "facebook/sam3"
OPEN_REPOSITORY = "google/owlv2-base-patch16"
REFUSALS: dict[str, str] = {
    "not_sent": (
        f"Access to model {GATED_REPOSITORY} is restricted and you are not in the authorized list. "
        + f"Visit https://huggingface.co/{GATED_REPOSITORY} to ask for access."
    ),
    "pending": f"Your request to access model {GATED_REPOSITORY} is awaiting a review from the repo authors.",
    "declined": f"Your request to access model {GATED_REPOSITORY} has been rejected by the repo's authors.",
    "other": f"Access to model {GATED_REPOSITORY} is restricted.",
}


class FakeHub:
    """
    Hugging Face Hub behind an ``httpx2.MockTransport``.

    It has one valid token, a gated repository reviewed by hand, the accounts its owner approved, the refusal it
    words, and a device login answering a scripted sequence of polls.
    """

    def __init__(self) -> None:
        self.approved_accounts: set[str] = set()
        self.refusal: str = REFUSALS["not_sent"]
        self.is_unreachable: bool = False
        self.poll_answers: list[tuple[int, dict[str, object]]] = []
        self.requests: list[httpx2.Request] = []
        self.polled: threading.Event = threading.Event()
        self.device_answer: dict[str, object] = {
            "device_code": "device-secret",
            "user_code": "ABCD-1234",
            "verification_uri": "https://huggingface.co/device",
            "verification_uri_complete": "https://huggingface.co/device?user_code=ABCD-1234",
            "interval": 0.01,
            "expires_in": 900,
        }
        self.on_poll: Callable[[], None] = self.polled.set

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def count(self, path_suffix: str) -> int:
        return sum(1 for request in self.requests if request.url.path.endswith(path_suffix))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.is_unreachable:
            raise httpx2.ConnectError("offline", request=request)
        authorization: str | None = request.headers.get("Authorization")
        token: str | None = None if authorization is None else authorization.removeprefix("Bearer ")
        path: str = request.url.path
        if path == "/api/whoami-v2":
            return self._whoami(token)
        if path.endswith("/auth-check"):
            return self._auth_check(path.removeprefix("/api/models/").removesuffix("/auth-check"), token)
        if path.startswith("/api/models/"):
            repository: str = path.removeprefix("/api/models/")
            return httpx2.Response(
                200, json={"id": repository, "gated": "manual" if repository == GATED_REPOSITORY else False}
            )
        if path == "/oauth/device":
            return httpx2.Response(200, json=self.device_answer)
        if path == "/oauth/token":
            self.on_poll()
            status, answer = (
                self.poll_answers.pop(0) if self.poll_answers else (400, {"error": "authorization_pending"})
            )
            return httpx2.Response(status, json=answer)
        return httpx2.Response(404)

    def bodies(self, path: str) -> Sequence[dict[str, str]]:
        return [
            dict(httpx2.QueryParams(request.content.decode())) for request in self.requests if request.url.path == path
        ]

    def _whoami(self, token: str | None) -> httpx2.Response:
        if token != VALID_TOKEN:
            return httpx2.Response(401, json={"error": "Invalid credentials in Authorization header"})
        return httpx2.Response(
            200,
            content=json.dumps(
                {
                    "name": ACCOUNT_NAME,
                    "fullname": "Some One",
                    "orgs": [{"name": "team"}],
                    "auth": {"accessToken": {"displayName": "laptop", "role": "read"}},
                }
            ),
        )

    def _auth_check(self, repository: str, token: str | None) -> httpx2.Response:
        if token is not None and token != VALID_TOKEN:
            return httpx2.Response(401, headers={"X-Error-Message": "Invalid credentials in Authorization header"})
        if repository not in (GATED_REPOSITORY, OPEN_REPOSITORY):
            return httpx2.Response(404, headers={"X-Error-Code": "RepoNotFound", "X-Error-Message": "Not found"})
        if repository == GATED_REPOSITORY and (token is None or ACCOUNT_NAME not in self.approved_accounts):
            return httpx2.Response(
                401 if token is None else 403,
                headers={
                    "X-Error-Code": "GatedRepo",
                    "X-Error-Message": "Please log in." if token is None else self.refusal,
                },
            )
        return httpx2.Response(200)
