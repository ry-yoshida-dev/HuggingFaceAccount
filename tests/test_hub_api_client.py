import threading
import time
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import httpx2
import pytest
from silent_handler import SilentHandler

from hugging_face_account import (
    AccessStatus,
    AccessToken,
    AccountIdentity,
    Gating,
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

    @staticmethod
    def _client(answer: httpx2.Response | httpx2.HTTPError) -> HubApiClient:
        def handle(_request: httpx2.Request) -> httpx2.Response:
            if isinstance(answer, httpx2.HTTPError):
                raise answer
            return answer

        return HubApiClient(
            "https://hub.test", timeout_seconds=1.0, user_agent="test", transport=httpx2.MockTransport(handle)
        )

    def test_invalid_arguments_are_refused(self) -> None:
        with pytest.raises(ValueError, match="endpoint"):
            _ = HubApiClient("", timeout_seconds=1.0, user_agent="test")
        for seconds in (0.0, -1.0):
            with pytest.raises(ValueError, match="timeout_seconds"):
                _ = HubApiClient("https://hub.test", timeout_seconds=seconds, user_agent="test")

    @pytest.mark.parametrize(
        ("answer", "message"),
        [
            (httpx2.Response(200, text="<html>"), "not JSON"),
            (httpx2.Response(200, json=["someone"]), "not an object"),
            (httpx2.Response(200, json={"name": ""}), "account name"),
            (httpx2.Response(503, json={"error": "Overloaded"}), "503 to /api/whoami-v2: Overloaded"),
            (httpx2.Response(503, headers={"X-Error-Message": "Later"}, json={"error": "Overloaded"}), "Later"),
            (httpx2.TooManyRedirects("too many"), "otherwise than expected"),
        ],
    )
    def test_unusable_identity_answers(self, answer: httpx2.Response | httpx2.HTTPError, message: str) -> None:
        with self._client(answer) as client, pytest.raises(HubResponseError, match=message):
            _ = client.whoami(AccessToken("hf_valid"))

    @pytest.mark.parametrize("auth", [None, {}, {"accessToken": None}, {"accessToken": {"displayName": ""}}])
    def test_token_without_a_name(self, auth: object) -> None:
        with self._client(httpx2.Response(200, json={"name": "someone", "auth": auth})) as client:
            assert client.whoami(AccessToken("hf_valid")) == AccountIdentity(name="someone", token_name=None)

    @pytest.mark.parametrize(
        ("gated", "gating"),
        [
            (False, Gating.NOT_GATED),
            ("auto", Gating.AUTOMATIC),
            ("manual", Gating.MANUAL),
            (True, Gating.UNKNOWN),
            ("another", Gating.UNKNOWN),
            (None, Gating.UNKNOWN),
        ],
    )
    def test_gating_kinds(self, gated: object, gating: Gating) -> None:
        with self._client(httpx2.Response(200, json={"gated": gated})) as client:
            assert client.gating(REPOSITORY, RepositoryType.MODEL, None) is gating

    def test_gating_of_hidden_repositories_and_broken_servers(self) -> None:
        with self._client(httpx2.Response(404)) as client:
            assert client.gating(REPOSITORY, RepositoryType.MODEL, None) is Gating.UNKNOWN
        with self._client(httpx2.Response(500)) as client, pytest.raises(HubResponseError, match="500"):
            _ = client.gating(REPOSITORY, RepositoryType.MODEL, None)

    def test_requests_name_the_program_and_carry_the_token(self) -> None:
        requests: list[httpx2.Request] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return httpx2.Response(200, json={"gated": False})

        with HubApiClient(
            "https://hub.test", timeout_seconds=1.0, user_agent="program", transport=httpx2.MockTransport(handle)
        ) as client:
            _ = client.gating(REPOSITORY, RepositoryType.SPACE, AccessToken("hf_valid"))
        assert requests[0].url.path == f"/api/spaces/{REPOSITORY}"
        assert requests[0].headers["Authorization"] == "Bearer hf_valid"
        assert requests[0].headers["User-Agent"] == "program"
