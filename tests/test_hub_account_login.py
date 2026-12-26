import threading
from collections.abc import Iterator

import pytest
from fake_hub import ACCOUNT_NAME, VALID_TOKEN, FakeHub

from hugging_face_account import (
    AccessToken,
    AnonymousCredential,
    BrowserLogin,
    EnvironmentCredential,
    GivenCredential,
    HubAccount,
    HubOfflineError,
    HubSettings,
    LoginCancelledError,
    LoginDeniedError,
    LoginExpiredError,
    LoginNotEffectiveError,
    StoredCredential,
    TokenRejectedError,
    TokenStore,
)

ENDPOINT = "https://hub.test"
CLIENT_ID = "client"
WAIT_SECONDS = 5.0


class TestHubAccountLogin:
    """
    Logins are checked before they are stored where ``hf auth login`` stores them.

    A browser login polls until approved and stores the token with its refresh token; denied, expired, and cancelled
    logins store nothing; a login the credential would not use is refused, and logging out removes the active token.
    """

    @pytest.fixture
    def hub(self) -> FakeHub:
        return FakeHub()

    @pytest.fixture
    def account(self, hub: FakeHub) -> Iterator[HubAccount]:
        with HubAccount(HubSettings(endpoint=ENDPOINT), oauth_client_id=CLIENT_ID, transport=hub.transport) as account:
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
            HubSettings(endpoint=ENDPOINT, credential=AnonymousCredential()),
            HubSettings(endpoint=ENDPOINT, credential=GivenCredential(AccessToken("hf_given"))),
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
            HubSettings(endpoint=ENDPOINT, credential=EnvironmentCredential()), transport=hub.transport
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
        assert all(body["client_id"] == CLIENT_ID for body in hub.bodies("/oauth/token"))
        with pytest.raises(ValueError):
            _ = account.finish_browser_login(login)

    @pytest.mark.parametrize(
        ("error", "raised"), [("access_denied", LoginDeniedError), ("expired_token", LoginExpiredError)]
    )
    def test_ended_browser_login_stores_nothing(
        self, hub: FakeHub, account: HubAccount, error: str, raised: type[Exception]
    ) -> None:
        hub.poll_answers = [(400, {"error": error})]
        with pytest.raises(raised):
            _ = account.finish_browser_login(account.start_browser_login())
        assert TokenStore().read(is_refreshed=False) is None

    def test_cancelled_browser_login_stops_waiting_at_once(self, hub: FakeHub, account: HubAccount) -> None:
        hub.poll_answers = [(400, {"error": "slow_down"})]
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
        waiter.join(HubAccount.SLOW_DOWN_SECONDS / 2)
        assert not waiter.is_alive()
        assert len(outcome) == 1
        assert TokenStore().read(is_refreshed=False) is None

    def test_browser_login_expires_on_the_clock(self, hub: FakeHub) -> None:
        now: list[float] = [0.0]
        account: HubAccount = HubAccount(
            HubSettings(endpoint=ENDPOINT), oauth_client_id=CLIENT_ID, transport=hub.transport, clock=lambda: now[0]
        )
        login: BrowserLogin = account.start_browser_login()
        now[0] = login.deadline
        with pytest.raises(LoginExpiredError):
            _ = account.finish_browser_login(login)

    def test_log_out_removes_the_login(self, account: HubAccount) -> None:
        _ = account.log_in_with_token(AccessToken(VALID_TOKEN))
        assert account.log_out()
        assert account.identity() is None
        assert HubSettings(credential=StoredCredential()).token() is None
