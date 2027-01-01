import configparser
import threading
import time
from collections.abc import Iterator

import httpx2
import pytest
from fake_hub import ACCOUNT_NAME, VALID_TOKEN, FakeHub
from huggingface_hub import constants
from huggingface_hub.utils import _http  # pyright: ignore[reportPrivateUsage]

from hugging_face_account import (
    AccessToken,
    BrowserLogin,
    CredentialSource,
    HubAccount,
    HubOfflineError,
    HubResponseError,
    HubSettings,
    HubUnreachableError,
    LoginCancelledError,
    LoginDeniedError,
    LoginExpiredError,
    LoginNotEffectiveError,
    TokenRejectedError,
    TokenStore,
    UnsupportedEndpointError,
)

ENDPOINT = "https://hub.test"
WAIT_SECONDS = 5.0


class TestHubAccountLogin:
    """
    Logins are checked before they are stored where ``hf auth login`` stores them.

    A browser login polls until approved and stores the token with its refresh token; denied, expired, and cancelled
    logins store nothing; a login the credential would not use is refused, and logging out removes the active token.
    """

    @pytest.fixture
    def hub(self, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeHub]:
        """Fake Hub that also answers the requests ``huggingface_hub`` sends for browser logins."""
        hub: FakeHub = FakeHub()
        with httpx2.Client(transport=hub.transport, event_hooks={"request": [_http.hf_request_event_hook]}) as session:
            monkeypatch.setattr("huggingface_hub.utils._oauth_device.get_session", lambda: session)
            monkeypatch.setattr(constants, "ENDPOINT", ENDPOINT)
            yield hub

    @pytest.fixture
    def account(self, hub: FakeHub) -> Iterator[HubAccount]:
        with HubAccount(HubSettings(endpoint=ENDPOINT), transport=hub.transport) as account:
            yield account

    def test_token_login_stores_an_accepted_token(self, account: HubAccount) -> None:
        assert account.log_in_with_token(AccessToken.parse(f"  {VALID_TOKEN} ")).name == ACCOUNT_NAME
        assert TokenStore().read(is_refreshed=False) == AccessToken(VALID_TOKEN)
        identity = account.identity()
        assert identity is not None and identity.name == ACCOUNT_NAME

    def test_token_login_refuses_wrong_and_organization_tokens(self, account: HubAccount) -> None:
        with pytest.raises(TokenRejectedError):
            _ = account.log_in_with_token(AccessToken("hf_wrong"))
        with pytest.raises(TokenRejectedError):
            _ = account.log_in_with_token(AccessToken("api_org_token"))
        assert TokenStore().read(is_refreshed=False) is None

    def test_token_login_tells_when_the_hub_cannot_be_reached(self, hub: FakeHub, account: HubAccount) -> None:
        hub.is_unreachable = True
        with pytest.raises(ConnectionError):
            _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        assert TokenStore().read(is_refreshed=False) is None

    @pytest.mark.parametrize(
        "settings",
        [
            HubSettings(endpoint=ENDPOINT, credential=CredentialSource.ANONYMOUS),
            HubSettings(endpoint=ENDPOINT).with_token(AccessToken("hf_given")),
        ],
    )
    def test_login_the_credential_would_not_use_is_refused(self, hub: FakeHub, settings: HubSettings) -> None:
        account: HubAccount = HubAccount(settings, transport=hub.transport)
        with pytest.raises(LoginNotEffectiveError):
            _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        with pytest.raises(LoginNotEffectiveError):
            _ = account.start_browser_login()
        with pytest.raises(LoginNotEffectiveError):
            _ = account.log_out()
        assert hub.requests == []

    def test_login_is_refused_while_an_environment_token_overrides_it(
        self, hub: FakeHub, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        account: HubAccount = HubAccount(
            HubSettings(endpoint=ENDPOINT, credential=CredentialSource.ENVIRONMENT), transport=hub.transport
        )
        monkeypatch.setenv("HF_TOKEN", "hf_environment")
        with pytest.raises(LoginNotEffectiveError):
            _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        monkeypatch.delenv("HF_TOKEN")
        assert account.log_in_with_token(AccessToken(VALID_TOKEN)).name == ACCOUNT_NAME

    def test_offline_login_is_refused_but_logout_works(self, hub: FakeHub) -> None:
        TokenStore().save(AccessToken(VALID_TOKEN), "laptop")
        account: HubAccount = HubAccount(HubSettings(endpoint=ENDPOINT, is_offline=True), transport=hub.transport)
        with pytest.raises(HubOfflineError):
            _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        with pytest.raises(HubOfflineError):
            _ = account.start_browser_login()
        assert account.log_out()
        assert not account.log_out()
        assert hub.requests == []

    def test_browser_login_stores_the_granted_token(self, hub: FakeHub, account: HubAccount) -> None:
        hub.poll_answers = [
            (400, {"error": "authorization_pending"}),
            (503, {}),
            (200, {"access_token": VALID_TOKEN, "refresh_token": "hf_refresh", "expires_in": 3600}),
        ]
        login: BrowserLogin = account.start_browser_login()
        assert login.verification_url.endswith("user_code=ABCD-1234")
        assert "device-secret" not in repr(login)
        assert account.finish_browser_login(login).name == ACCOUNT_NAME
        assert TokenStore().read(is_refreshed=False) == AccessToken(VALID_TOKEN)
        assert all(body["client_id"] == constants.DEVICE_CODE_OAUTH_CLIENT_ID for body in hub.bodies("/oauth/token"))
        assert all(str(request.url).startswith(ENDPOINT) for request in hub.requests)
        stored: configparser.ConfigParser = configparser.ConfigParser(interpolation=None)
        _ = stored.read(constants.HF_STORED_TOKENS_PATH)
        assert stored["laptop"]["refresh_token"] == "hf_refresh"
        assert int(stored["laptop"]["expires_at"]) > time.time()
        with pytest.raises(ValueError):
            _ = account.finish_browser_login(login)

    @pytest.mark.parametrize(
        ("error", "raised"),
        [
            ("access_denied", LoginDeniedError),
            ("expired_token", LoginExpiredError),
            ("invalid_client", HubResponseError),
        ],
    )
    def test_ended_browser_login_stores_nothing(
        self, hub: FakeHub, account: HubAccount, error: str, raised: type[Exception]
    ) -> None:
        hub.poll_answers = [(400, {"error": error})]
        with pytest.raises(raised):
            _ = account.finish_browser_login(account.start_browser_login())
        assert TokenStore().read(is_refreshed=False) is None

    def test_cancelled_browser_login_stops_waiting_at_its_next_poll(self, hub: FakeHub, account: HubAccount) -> None:
        login: BrowserLogin = account.start_browser_login()
        outcome: list[LoginCancelledError] = []

        def finish() -> None:
            try:
                _ = account.finish_browser_login(login)
            except LoginCancelledError as error:
                outcome.append(error)

        waiter: threading.Thread = threading.Thread(target=finish)
        waiter.start()
        assert hub.polled.wait(WAIT_SECONDS)
        account.cancel_browser_logins()
        waiter.join(WAIT_SECONDS)
        assert not waiter.is_alive()
        assert len(outcome) == 1
        assert TokenStore().read(is_refreshed=False) is None

    def test_login_cancelled_while_it_is_approved_stores_nothing(self, hub: FakeHub, account: HubAccount) -> None:
        login: BrowserLogin = account.start_browser_login()
        hub.poll_answers = [(200, {"access_token": VALID_TOKEN})]
        hub.on_poll = login.cancel
        with pytest.raises(LoginCancelledError):
            _ = account.finish_browser_login(login)
        assert hub.count("/oauth/token") == 1
        assert TokenStore().read(is_refreshed=False) is None

    def test_login_cancelled_before_waiting_does_not_poll(self, hub: FakeHub, account: HubAccount) -> None:
        login: BrowserLogin = account.start_browser_login()
        login.cancel()
        with pytest.raises(LoginCancelledError):
            _ = account.finish_browser_login(login)
        assert hub.count("/oauth/token") == 0

    def test_browser_login_expires_without_an_approval(self, hub: FakeHub, account: HubAccount) -> None:
        hub.device_answer["expires_in"] = 0.05
        with pytest.raises(LoginExpiredError):
            _ = account.finish_browser_login(account.start_browser_login())
        assert TokenStore().read(is_refreshed=False) is None

    def test_browser_login_at_another_endpoint_is_refused(self, hub: FakeHub) -> None:
        account: HubAccount = HubAccount(HubSettings(endpoint="https://mirror.test"), transport=hub.transport)
        with pytest.raises(UnsupportedEndpointError, match="https://mirror.test"):
            _ = account.start_browser_login()
        assert hub.requests == []

    def test_browser_login_tells_why_it_cannot_start(
        self, hub: FakeHub, account: HubAccount, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        hub.is_unreachable = True
        with pytest.raises(HubUnreachableError):
            _ = account.start_browser_login()
        hub.is_unreachable = False
        hub.device_answer = {"verification_uri": "https://huggingface.co/device"}
        with pytest.raises(HubResponseError):
            _ = account.start_browser_login()
        monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)
        with pytest.raises(HubOfflineError):
            _ = account.start_browser_login()

    def test_browser_login_ends_when_the_process_goes_offline(
        self, hub: FakeHub, account: HubAccount, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        login: BrowserLogin = account.start_browser_login()
        monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)
        with pytest.raises(HubOfflineError):
            _ = account.finish_browser_login(login)
        assert hub.count("/oauth/token") == 0

    def test_browser_login_without_a_usable_token_stores_nothing(self, hub: FakeHub, account: HubAccount) -> None:
        hub.poll_answers = [(200, {"access_token": ""})]
        with pytest.raises(HubResponseError):
            _ = account.finish_browser_login(account.start_browser_login())
        assert TokenStore().read(is_refreshed=False) is None

    def test_refused_login_request_is_told(self, hub: FakeHub, account: HubAccount) -> None:
        hub.device_answer = {**hub.device_answer, "user_code": ""}
        with pytest.raises(HubResponseError, match="without its codes"):
            _ = account.start_browser_login()

    def test_login_codes_must_not_be_empty(self, account: HubAccount) -> None:
        device = account.start_browser_login().device
        with pytest.raises(ValueError, match="user_code"):
            _ = BrowserLogin(user_code="", verification_url="https://huggingface.co/device", device=device)

    def test_log_out_removes_the_login(self, account: HubAccount) -> None:
        _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        assert account.log_out()
        assert account.identity() is None
        assert HubSettings(credential=CredentialSource.STORED).token() is None
