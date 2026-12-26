import pytest
from fake_hub import ACCOUNT_NAME, GATED_REPOSITORY, OPEN_REPOSITORY, REFUSALS, VALID_TOKEN, FakeHub

from hugging_face_account import (
    AccessRequest,
    AccessStatus,
    AccessToken,
    AccountIdentity,
    AnonymousCredential,
    Gating,
    GivenCredential,
    HubAccount,
    HubOfflineError,
    HubSettings,
    HubUnreachableError,
    RepositoryAccessError,
    TokenRejectedError,
    TokenStore,
)

RETRY_SECONDS = 60.0


class TestHubAccountAccess:
    """
    Access to repositories follows the answers of the Hub.

    A gated repository needs a login without a valid token and the owner's approval with one; where the request
    stands is read from the refusal, and the gating is asked once; downloadable repositories are asked once per
    token, offline settings send nothing, and an unreachable Hub is not asked again for a while.
    """

    @pytest.fixture
    def hub(self) -> FakeHub:
        return FakeHub()

    @pytest.fixture
    def now(self) -> list[float]:
        return [100.0]

    def _account(self, hub: FakeHub, now: list[float], settings: HubSettings | None = None) -> HubAccount:
        return HubAccount(
            HubSettings(endpoint="https://hub.test") if settings is None else settings,
            unreachable_retry_seconds=RETRY_SECONDS,
            transport=hub.transport,
            clock=lambda: now[0],
        )

    def _log_in(self) -> None:
        TokenStore().save(AccessToken(VALID_TOKEN), "laptop")

    def test_gated_repository_needs_a_login_without_a_token(self, hub: FakeHub, now: list[float]) -> None:
        assert self._account(hub, now).access_to(GATED_REPOSITORY) is AccessStatus.LOGIN_NEEDED
        assert "Authorization" not in hub.requests[0].headers

    def test_gated_repository_needs_a_login_with_a_refused_token(self, hub: FakeHub, now: list[float]) -> None:
        TokenStore().save(AccessToken("hf_revoked"), "old")
        assert self._account(hub, now).access_to(GATED_REPOSITORY) is AccessStatus.LOGIN_NEEDED

    def test_gated_repository_needs_approval_when_logged_in(self, hub: FakeHub, now: list[float]) -> None:
        self._log_in()
        account: HubAccount = self._account(hub, now)
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.APPROVAL_NEEDED
        assert account.identity() == AccountIdentity(
            name=ACCOUNT_NAME, full_name="Some One", organizations=("team",), token_name="laptop", token_role="read"
        )
        assert hub.count("/whoami-v2") == 1

    def test_missing_repository_is_not_found(self, hub: FakeHub, now: list[float]) -> None:
        assert self._account(hub, now).access_to("owner/missing") is AccessStatus.NOT_FOUND

    @pytest.mark.parametrize(
        ("refusal", "request_state"),
        [
            (REFUSALS["not_sent"], AccessRequest.NOT_SENT),
            (REFUSALS["pending"], AccessRequest.PENDING),
            (REFUSALS["declined"], AccessRequest.DECLINED),
            (REFUSALS["other"], AccessRequest.UNCLEAR),
        ],
    )
    def test_request_is_told_by_the_refusal(
        self, hub: FakeHub, now: list[float], refusal: str, request_state: AccessRequest
    ) -> None:
        self._log_in()
        hub.refusal = refusal
        assert self._account(hub, now).access_request(GATED_REPOSITORY) is request_state

    def test_request_is_unclear_without_a_token_or_hub(self, hub: FakeHub, now: list[float]) -> None:
        assert self._account(hub, now).access_request(GATED_REPOSITORY) is AccessRequest.UNCLEAR
        self._log_in()
        hub.is_unreachable = True
        assert self._account(hub, now).access_request(GATED_REPOSITORY) is AccessRequest.UNCLEAR

    def test_gating_is_asked_once(self, hub: FakeHub, now: list[float]) -> None:
        account: HubAccount = self._account(hub, now)
        assert account.gating(GATED_REPOSITORY) is Gating.MANUAL
        assert account.gating(GATED_REPOSITORY) is Gating.MANUAL
        assert account.gating(OPEN_REPOSITORY) is Gating.NOT_GATED
        assert hub.count("/sam3") == 1

    def test_gating_is_unknown_when_unreachable(self, hub: FakeHub, now: list[float]) -> None:
        hub.is_unreachable = True
        assert self._account(hub, now).gating(GATED_REPOSITORY) is Gating.UNKNOWN

    def test_granted_repository_is_asked_once_per_token(self, hub: FakeHub, now: list[float]) -> None:
        self._log_in()
        hub.approved_accounts.add(ACCOUNT_NAME)
        account: HubAccount = self._account(hub, now)
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.GRANTED
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.GRANTED
        assert hub.count("/auth-check") == 1
        TokenStore().save(AccessToken("hf_other"), "other")
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.LOGIN_NEEDED
        assert hub.count("/auth-check") == 2

    def test_open_repository_is_granted_without_a_token(self, hub: FakeHub, now: list[float]) -> None:
        assert self._account(hub, now).access_to(OPEN_REPOSITORY) is AccessStatus.GRANTED

    def test_unreachable_hub_is_not_asked_again_for_a_while(self, hub: FakeHub, now: list[float]) -> None:
        account: HubAccount = self._account(hub, now)
        hub.is_unreachable = True
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.UNKNOWN
        hub.is_unreachable = False
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.UNKNOWN
        assert hub.count("/auth-check") == 1
        now[0] += RETRY_SECONDS
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.LOGIN_NEEDED
        assert hub.count("/auth-check") == 2

    def test_offline_settings_send_nothing(self, hub: FakeHub, now: list[float]) -> None:
        self._log_in()
        account: HubAccount = self._account(hub, now, HubSettings(endpoint="https://hub.test", is_offline=True))
        assert account.access_to(GATED_REPOSITORY) is AccessStatus.UNKNOWN
        assert account.access_request(GATED_REPOSITORY) is AccessRequest.UNCLEAR
        assert account.gating(GATED_REPOSITORY) is Gating.UNKNOWN
        with pytest.raises(HubOfflineError):
            _ = account.identity()
        assert hub.requests == []

    def test_require_access_raises_with_what_is_needed(self, hub: FakeHub, now: list[float]) -> None:
        account: HubAccount = self._account(hub, now)
        with pytest.raises(RepositoryAccessError) as raised:
            _ = account.require_access(GATED_REPOSITORY)
        assert raised.value.status is AccessStatus.LOGIN_NEEDED
        assert account.require_access(OPEN_REPOSITORY) is AccessStatus.GRANTED

    def test_identity_tells_no_token_and_refused_tokens(self, hub: FakeHub, now: list[float]) -> None:
        assert self._account(hub, now).identity() is None
        given: HubSettings = HubSettings(endpoint="https://hub.test", credential=GivenCredential(AccessToken("hf_bad")))
        with pytest.raises(TokenRejectedError):
            _ = self._account(hub, now, given).identity()
        hub.is_unreachable = True
        with pytest.raises(HubUnreachableError):
            _ = self._account(hub, now, given).identity()

    def test_anonymous_settings_send_no_token_although_logged_in(self, hub: FakeHub, now: list[float]) -> None:
        self._log_in()
        anonymous: HubSettings = HubSettings(endpoint="https://hub.test", credential=AnonymousCredential())
        assert self._account(hub, now, anonymous).access_to(GATED_REPOSITORY) is AccessStatus.LOGIN_NEEDED
        assert all("Authorization" not in request.headers for request in hub.requests)

    def test_requests_go_to_the_endpoint_of_the_settings(self, hub: FakeHub, now: list[float]) -> None:
        _ = self._account(hub, now).access_to(OPEN_REPOSITORY)
        assert str(hub.requests[0].url) == f"https://hub.test/api/models/{OPEN_REPOSITORY}/auth-check"

    def test_invalid_repository_id_is_refused(self, hub: FakeHub, now: list[float]) -> None:
        with pytest.raises(ValueError):
            _ = self._account(hub, now).access_to("a/b/c")
