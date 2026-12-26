import threading
import time
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import httpx2
import pytest
from silent_handler import SilentHandler

from hugging_face_account import (
    AccessStatus,
    HubAccount,
    HubResponseError,
    HubSettings,
    HubUnreachableError,
    RepositoryType,
)
from hugging_face_account.hub_api import AccessOutcome, HubApiClient

TIMEOUT_SECONDS = 0.2
REPOSITORY = "owner/model"


class TestHubApiClient:
    """A Hub that never answers is given up after the timeout, and unexpected answers are told apart from refusals."""

    @pytest.fixture
    def silent_endpoint(self) -> Iterator[str]:
        server: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), SilentHandler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        SilentHandler.released.set()
        server.shutdown()

    def test_a_hub_that_never_answers_is_given_up(self, silent_endpoint: str) -> None:
        started_at: float = time.monotonic()
        with HubApiClient(silent_endpoint, timeout_seconds=TIMEOUT_SECONDS, user_agent="test") as client:
            with pytest.raises(HubUnreachableError):
                _ = client.check_access(REPOSITORY, RepositoryType.MODEL, None)
        account: HubAccount = HubAccount(HubSettings(endpoint=silent_endpoint), timeout_seconds=TIMEOUT_SECONDS)
        assert account.access_to(REPOSITORY) is AccessStatus.UNKNOWN
        assert time.monotonic() - started_at < 5.0

    def test_server_errors_are_not_refusals(self) -> None:
        transport: httpx2.MockTransport = httpx2.MockTransport(lambda _request: httpx2.Response(500))
        with HubApiClient("https://hub.test", timeout_seconds=1.0, user_agent="test", transport=transport) as client:
            with pytest.raises(HubResponseError):
                _ = client.check_access(REPOSITORY, RepositoryType.MODEL, None)
        account: HubAccount = HubAccount(HubSettings(endpoint="https://hub.test"), transport=transport)
        assert account.access_to(REPOSITORY) is AccessStatus.UNKNOWN

    def test_private_repository_without_a_token_is_not_found(self) -> None:
        transport: httpx2.MockTransport = httpx2.MockTransport(
            lambda _request: httpx2.Response(401, headers={"X-Error-Code": "RepoNotFound"})
        )
        with HubApiClient("https://hub.test", timeout_seconds=1.0, user_agent="test", transport=transport) as client:
            assert client.check_access(REPOSITORY, RepositoryType.DATASET, None).outcome is AccessOutcome.NOT_FOUND

    def test_dataset_routes_are_used_for_datasets(self) -> None:
        paths: list[str] = []

        def answer(request: httpx2.Request) -> httpx2.Response:
            paths.append(request.url.path)
            return httpx2.Response(200)

        with HubApiClient(
            "https://hub.test", timeout_seconds=1.0, user_agent="test", transport=httpx2.MockTransport(answer)
        ) as client:
            _ = client.check_access(REPOSITORY, RepositoryType.DATASET, None)
        assert paths == [f"/api/datasets/{REPOSITORY}/auth-check"]
