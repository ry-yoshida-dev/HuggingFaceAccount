import time
from collections.abc import Callable
from threading import Lock
from types import TracebackType
from typing import ClassVar, Self

import httpx2

from .access import AccessRequest, AccessStatus, Gating
from .account_identity import AccountIdentity
from .authentication import AccessToken, BrowserLogin, TokenGrant, TokenStore
from .errors import (
    HubOfflineError,
    HubResponseError,
    HubUnreachableError,
    LoginCancelledError,
    LoginDeniedError,
    LoginExpiredError,
    LoginNotEffectiveError,
    RepositoryAccessError,
    TokenRejectedError,
)
from .hub_api import AccessCheck, AccessOutcome, DevicePoll, DevicePollStatus, HubApiClient
from .repository_id import RepositoryId
from .repository_type import RepositoryType
from .settings import HubSettings


class HubAccount:
    """
    The Hugging Face account of some settings: who it is, what it may download, and logging it in and out.

    Every request uses the token and endpoint of the settings, waits at most ``timeout_seconds``, and is never sent
    while the settings are offline. Answers that cannot change without a new token are remembered: repositories found
    downloadable per token, the gating of repositories, and the identity of tokens. A Hub found unreachable is not
    asked about access again for ``unreachable_retry_seconds``; logging in and asking the identity always try.

    A login is stored where ``hf auth login`` stores it, so the Hugging Face CLI and libraries use it too, and is only
    allowed when the credential of the settings reads that login. Logging in with the browser follows the device
    code flow of ``hf auth login`` (RFC 8628) against the endpoint of the settings. Thread-safe.
    """

    DEFAULT_TIMEOUT_SECONDS: ClassVar[float] = 10.0
    DEFAULT_UNREACHABLE_RETRY_SECONDS: ClassVar[float] = 60.0
    SLOW_DOWN_SECONDS: ClassVar[float] = 5.0
    USER_AGENT: ClassVar[str] = "hugging-face-account"
    REQUEST_WORDINGS: ClassVar[tuple[tuple[str, AccessRequest], ...]] = (
        ("awaiting a review", AccessRequest.PENDING),
        ("rejected", AccessRequest.DECLINED),
        ("not in the authorized list", AccessRequest.NOT_SENT),
    )

    def __init__(
        self,
        settings: HubSettings,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        unreachable_retry_seconds: float = DEFAULT_UNREACHABLE_RETRY_SECONDS,
        token_store: TokenStore | None = None,
        oauth_client_id: str | None = None,
        transport: httpx2.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        Use the account of some settings.

        Parameters
        ----------
        settings : HubSettings
            Token, endpoint, and offline mode of every request.
        timeout_seconds : float
            Longest wait for a connection or an answer of the Hub.
        unreachable_retry_seconds : float
            How long a Hub found unreachable is not asked about access again.
        token_store : TokenStore | None
            Stored login written by logging in and out; the one of ``hf auth login`` by default.
        oauth_client_id : str | None
            OAuth client of browser logins; the one of the Hugging Face CLI (``HF_DEVICE_CODE_OAUTH_CLIENT_ID``) by
            default.
        transport : httpx2.BaseTransport | None
            Transport sending the requests, such as a mock in tests; the network by default.
        clock : Callable[[], float]
            Monotonic clock in seconds, for the unreachable period and the deadline of browser logins.

        Raises
        ------
        ValueError
            If ``timeout_seconds`` is not positive, ``unreachable_retry_seconds`` is negative, or
            ``oauth_client_id`` is empty.
        """
        if unreachable_retry_seconds < 0:
            raise ValueError(f"unreachable_retry_seconds must not be negative. got {unreachable_retry_seconds}")
        if oauth_client_id is not None and not oauth_client_id:
            raise ValueError("oauth_client_id must not be empty.")
        self._settings: HubSettings = settings
        self._client: HubApiClient = HubApiClient(
            settings.resolved_endpoint, timeout_seconds=timeout_seconds, user_agent=self.USER_AGENT, transport=transport
        )
        self._unreachable_retry_seconds: float = unreachable_retry_seconds
        self._token_store: TokenStore = TokenStore() if token_store is None else token_store
        self._oauth_client_id: str | None = oauth_client_id
        self._clock: Callable[[], float] = clock
        self._lock: Lock = Lock()
        self._granted: set[tuple[str | None, RepositoryType, str]] = set()
        self._gatings: dict[tuple[RepositoryType, str], Gating] = {}
        self._identities: dict[str, AccountIdentity] = {}
        self._pending_logins: set[BrowserLogin] = set()
        self._unreachable_until: float | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    @property
    def settings(self) -> HubSettings:
        """
        Settings of every request.

        Returns
        -------
        HubSettings
            The settings given.
        """
        return self._settings

    def close(self) -> None:
        """Cancel waiting browser logins and close the connections to the Hub."""
        self.cancel_browser_logins()
        self._client.close()

    def identity(self) -> AccountIdentity | None:
        """
        Ask which account the token of the settings belongs to.

        Returns
        -------
        AccountIdentity | None
            ``None`` when the settings send no token.

        Raises
        ------
        HubOfflineError
            If the settings are offline.
        TokenRejectedError
            If the Hub does not accept the token.
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub answers otherwise than expected.
        """
        self._require_online()
        token: AccessToken | None = self._settings.token()
        return None if token is None else self._identity_of(token)

    def access_to(self, repository_id: str, repository_type: RepositoryType = RepositoryType.MODEL) -> AccessStatus:
        """
        Whether the files of a repository can be downloaded with the token of the settings.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository, e.g. ``"facebook/sam3"``.
        repository_type : RepositoryType
            Kind of repository.

        Returns
        -------
        AccessStatus
            ``UNKNOWN`` when the settings are offline, the Hub is unreachable or was a moment ago, or it answers
            otherwise than expected.

        Raises
        ------
        ValueError
            If ``repository_id`` is not a valid repository id.
        """
        RepositoryId.validate(repository_id)
        if self._settings.is_offline:
            return AccessStatus.UNKNOWN
        token: AccessToken | None = self._settings.token()
        key: tuple[str | None, RepositoryType, str] = (
            None if token is None else token.fingerprint,
            repository_type,
            repository_id,
        )
        with self._lock:
            if key in self._granted:
                return AccessStatus.GRANTED
        check: AccessCheck | None = self._check_access(repository_id, repository_type, token)
        if check is None:
            return AccessStatus.UNKNOWN
        match check.outcome:
            case AccessOutcome.ALLOWED:
                with self._lock:
                    self._granted.add(key)
                return AccessStatus.GRANTED
            case AccessOutcome.NOT_FOUND:
                return AccessStatus.NOT_FOUND
            case AccessOutcome.TOKEN_REJECTED:
                return AccessStatus.LOGIN_NEEDED
            case AccessOutcome.GATED:
                return AccessStatus.LOGIN_NEEDED if token is None else self._refused_access_of(token)

    def require_access(
        self, repository_id: str, repository_type: RepositoryType = RepositoryType.MODEL
    ) -> AccessStatus:
        """
        Make sure the files of a repository may be downloaded before loading them.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        repository_type : RepositoryType
            Kind of repository.

        Returns
        -------
        AccessStatus
            ``GRANTED``, or ``UNKNOWN`` when the Hub could not tell, in which case loading tells.

        Raises
        ------
        ValueError
            If ``repository_id`` is not a valid repository id.
        RepositoryAccessError
            If the Hub refuses the files, with what is needed.
        """
        status: AccessStatus = self.access_to(repository_id, repository_type)
        if status.is_refused:
            raise RepositoryAccessError(repository_id, status)
        return status

    def access_request(
        self, repository_id: str, repository_type: RepositoryType = RepositoryType.MODEL
    ) -> AccessRequest:
        """
        Where the request of the account for access to a repository shared on request stands.

        The Hub tells it only in the message refusing a download, e.g. *"Your request to access model ... is
        awaiting a review from the repo authors."*, so the message is matched against known wordings.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        repository_type : RepositoryType
            Kind of repository.

        Returns
        -------
        AccessRequest
            ``UNCLEAR`` when no token is sent, the account may download, the settings are offline, the Hub is
            unreachable, or its message is not one of the known wordings.

        Raises
        ------
        ValueError
            If ``repository_id`` is not a valid repository id.
        """
        RepositoryId.validate(repository_id)
        if self._settings.is_offline:
            return AccessRequest.UNCLEAR
        token: AccessToken | None = self._settings.token()
        if token is None:
            return AccessRequest.UNCLEAR
        check: AccessCheck | None = self._check_access(repository_id, repository_type, token)
        if check is None or check.outcome is not AccessOutcome.GATED:
            return AccessRequest.UNCLEAR
        message: str = check.server_message.lower()
        return next(
            (request for wording, request in self.REQUEST_WORDINGS if wording in message), AccessRequest.UNCLEAR
        )

    def gating(self, repository_id: str, repository_type: RepositoryType = RepositoryType.MODEL) -> Gating:
        """
        How a repository shares its files, e.g. whether its owner approves each request by hand.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        repository_type : RepositoryType
            Kind of repository.

        Returns
        -------
        Gating
            ``UNKNOWN`` when the settings are offline, the Hub is unreachable, or the repository is not visible; a
            known answer is remembered.

        Raises
        ------
        ValueError
            If ``repository_id`` is not a valid repository id.
        """
        RepositoryId.validate(repository_id)
        key: tuple[RepositoryType, str] = (repository_type, repository_id)
        with self._lock:
            known: Gating | None = self._gatings.get(key)
        if known is not None:
            return known
        if self._settings.is_offline or self._is_unreachable_now():
            return Gating.UNKNOWN
        try:
            gating: Gating = self._client.gating(repository_id, repository_type, self._settings.token())
        except HubUnreachableError:
            self._remember_unreachable()
            return Gating.UNKNOWN
        except HubResponseError:
            return Gating.UNKNOWN
        if gating is not Gating.UNKNOWN:
            with self._lock:
                self._gatings[key] = gating
        return gating

    def log_in_with_token(self, token: AccessToken) -> AccountIdentity:
        """
        Check an access token with the Hub and store it as the login, as ``hf auth login --token`` does.

        Parameters
        ----------
        token : AccessToken
            Token created on the Hugging Face website; ``AccessToken.parse`` reads a pasted one.

        Returns
        -------
        AccountIdentity
            Account the token belongs to.

        Raises
        ------
        HubOfflineError
            If the settings are offline.
        LoginNotEffectiveError
            If the credential of the settings does not read the stored login.
        TokenRejectedError
            If the token is an organization token or the Hub does not accept it; nothing is stored.
        HubUnreachableError
            If the Hub cannot be reached; nothing is stored.
        HubResponseError
            If the Hub answers otherwise than expected; nothing is stored.
        """
        self._require_online()
        self._require_effective_login()
        if token.is_organization_token:
            raise TokenRejectedError("Organization tokens cannot log in; use a token of a personal account.")
        identity: AccountIdentity = self._identity_of(token)
        self._token_store.save(token, identity.stored_token_name)
        return identity

    def start_browser_login(self) -> BrowserLogin:
        """
        Ask the Hub for a code the user approves on the website.

        Returns
        -------
        BrowserLogin
            Code and page to show the user; pass it to ``finish_browser_login``.

        Raises
        ------
        HubOfflineError
            If the settings are offline.
        LoginNotEffectiveError
            If the credential of the settings does not read the stored login.
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub refuses the request or answers otherwise than expected.
        """
        self._require_online()
        self._require_effective_login()
        login: BrowserLogin = self._reach(lambda: self._client.request_device_code(self._client_id(), self._clock))
        with self._lock:
            self._pending_logins.add(login)
        return login

    def finish_browser_login(self, login: BrowserLogin) -> AccountIdentity:
        """
        Wait until the user approves the code on the website, then store the login.

        Blocks for up to the lifetime of the code, about fifteen minutes, or until the login is cancelled. Network
        failures while waiting do not end the wait.

        Parameters
        ----------
        login : BrowserLogin
            Login started with ``start_browser_login`` of this account and not finished yet.

        Returns
        -------
        AccountIdentity
            Account logged in.

        Raises
        ------
        ValueError
            If the login was not started by this account or is already finished.
        HubOfflineError
            If the settings are offline.
        LoginCancelledError
            If the login was cancelled.
        LoginDeniedError
            If the user denied the request on the website.
        LoginExpiredError
            If the code expired before it was approved.
        TokenRejectedError
            If the Hub does not accept the token it issued.
        HubUnreachableError
            If the Hub cannot be reached once the token is issued.
        HubResponseError
            If the Hub answers with an unexpected OAuth error.
        """
        with self._lock:
            if login not in self._pending_logins:
                raise ValueError(f"No login of this account is waiting for the code {login.user_code}.")
        try:
            self._require_online()
            return self._store_grant(self._wait_for_grant(login))
        finally:
            with self._lock:
                self._pending_logins.discard(login)

    def cancel_browser_logins(self) -> None:
        """Stop waiting for every browser login of this account, e.g. when the program quits; safe from any thread."""
        with self._lock:
            logins: tuple[BrowserLogin, ...] = tuple(self._pending_logins)
        for login in logins:
            login.cancel()

    def log_out(self) -> bool:
        """
        Remove the active token of the stored login, as ``hf auth logout`` does for it, without touching git.

        Works offline, as nothing is sent to the Hub; the token stays valid on the website until it is deleted there.

        Returns
        -------
        bool
            False when nobody was logged in.

        Raises
        ------
        LoginNotEffectiveError
            If the credential of the settings does not read the stored login.
        """
        self._require_effective_login()
        return self._token_store.remove_active()

    def _wait_for_grant(self, login: BrowserLogin) -> TokenGrant:
        interval: float = login.interval_seconds
        client_id: str = self._client_id()
        while True:
            if login.is_cancelled:
                raise LoginCancelledError("The login was cancelled.")
            if self._clock() >= login.deadline:
                raise LoginExpiredError("The login code expired. Log in again.")
            poll: DevicePoll = self._client.poll_device_token(login, client_id)
            match poll.status:
                case DevicePollStatus.GRANTED if poll.grant is not None:
                    return poll.grant
                case DevicePollStatus.PENDING | DevicePollStatus.TRANSIENT:
                    pass
                case DevicePollStatus.SLOW_DOWN:
                    interval += self.SLOW_DOWN_SECONDS
                case DevicePollStatus.EXPIRED:
                    raise LoginExpiredError("The login code expired. Log in again.")
                case DevicePollStatus.DENIED:
                    raise LoginDeniedError("The login was denied on Hugging Face.")
                case DevicePollStatus.FAILED | DevicePollStatus.GRANTED:
                    raise HubResponseError(f"Hugging Face ended the login: {poll.message}")
            if login.wait(min(interval, max(login.deadline - self._clock(), 0.0))):
                raise LoginCancelledError("The login was cancelled.")

    def _store_grant(self, grant: TokenGrant) -> AccountIdentity:
        identity: AccountIdentity = self._identity_of(grant.access_token)
        expires_at: int | None = (
            None if grant.expires_in_seconds is None else int(time.time()) + grant.expires_in_seconds
        )
        self._token_store.save(
            grant.access_token, identity.stored_token_name, refresh_token=grant.refresh_token, expires_at=expires_at
        )
        return identity

    def _identity_of(self, token: AccessToken) -> AccountIdentity:
        with self._lock:
            known: AccountIdentity | None = self._identities.get(token.fingerprint)
        if known is not None:
            return known
        identity: AccountIdentity = self._reach(lambda: self._client.whoami(token))
        with self._lock:
            self._identities[token.fingerprint] = identity
        return identity

    def _check_access(
        self, repository_id: str, repository_type: RepositoryType, token: AccessToken | None
    ) -> AccessCheck | None:
        if self._is_unreachable_now():
            return None
        try:
            return self._client.check_access(repository_id, repository_type, token)
        except HubUnreachableError:
            self._remember_unreachable()
            return None
        except HubResponseError:
            return None

    def _refused_access_of(self, token: AccessToken) -> AccessStatus:
        try:
            _ = self._identity_of(token)
        except TokenRejectedError:
            return AccessStatus.LOGIN_NEEDED
        except (HubUnreachableError, HubResponseError):
            return AccessStatus.UNKNOWN
        return AccessStatus.APPROVAL_NEEDED

    def _reach[T](self, request: Callable[[], T]) -> T:
        """Send a request the user asked for, whatever the Hub answered before, remembering whether it was reached."""
        try:
            answer: T = request()
        except HubUnreachableError:
            self._remember_unreachable()
            raise
        with self._lock:
            self._unreachable_until = None
        return answer

    def _is_unreachable_now(self) -> bool:
        with self._lock:
            return self._unreachable_until is not None and self._clock() < self._unreachable_until

    def _remember_unreachable(self) -> None:
        with self._lock:
            self._unreachable_until = self._clock() + self._unreachable_retry_seconds

    def _require_online(self) -> None:
        if self._settings.is_offline:
            raise HubOfflineError("The settings are offline, so the Hub is not asked.")

    def _require_effective_login(self) -> None:
        if not self._settings.credential.is_login_effective:
            raise LoginNotEffectiveError(
                f"{type(self._settings.credential).__name__} does not use the stored login, so logging in or out "
                + "would not change the token of these settings."
            )

    def _client_id(self) -> str:
        if self._oauth_client_id is not None:
            return self._oauth_client_id
        from huggingface_hub import constants

        return constants.DEVICE_CODE_OAUTH_CLIENT_ID
