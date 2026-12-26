from collections.abc import Callable, Mapping
from types import TracebackType
from typing import ClassVar, Self, cast

import httpx2

from ..access import Gating
from ..account_identity import AccountIdentity
from ..authentication import AccessToken, BrowserLogin, TokenGrant
from ..errors import HubResponseError, HubUnreachableError, TokenRejectedError
from ..repository_type import RepositoryType
from .access_check import AccessCheck
from .access_outcome import AccessOutcome
from .device_poll import DevicePoll
from .device_poll_status import DevicePollStatus


class HubApiClient:
    """
    The few routes of the Hub API an account needs, sent to one endpoint with a bounded wait.

    ``huggingface_hub`` sends through one client per process whose requests wait forever and fail while its global
    offline mode is on; this client has its own connection pool and timeout, so settings of different endpoints are
    used side by side, and a Hub that never answers is given up.
    """

    UNAUTHORIZED: ClassVar[int] = 401
    NOT_FOUND: ClassVar[int] = 404
    SERVER_ERROR: ClassVar[int] = 500
    ERROR_CODE_HEADER: ClassVar[str] = "X-Error-Code"
    ERROR_MESSAGE_HEADER: ClassVar[str] = "X-Error-Message"
    GATED_CODE: ClassVar[str] = "GatedRepo"
    NOT_FOUND_CODE: ClassVar[str] = "RepoNotFound"
    INVALID_CREDENTIALS: ClassVar[str] = "Invalid credentials in Authorization header"
    DEVICE_GRANT_TYPE: ClassVar[str] = "urn:ietf:params:oauth:grant-type:device_code"
    DEFAULT_POLL_INTERVAL_SECONDS: ClassVar[float] = 5.0
    DEFAULT_CODE_LIFETIME_SECONDS: ClassVar[float] = 900.0
    POLL_STATUSES: ClassVar[Mapping[str, DevicePollStatus]] = {
        "authorization_pending": DevicePollStatus.PENDING,
        "slow_down": DevicePollStatus.SLOW_DOWN,
        "expired_token": DevicePollStatus.EXPIRED,
        "access_denied": DevicePollStatus.DENIED,
    }

    def __init__(
        self,
        endpoint: str,
        *,
        timeout_seconds: float,
        user_agent: str,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        """
        Open a connection pool to one endpoint.

        Parameters
        ----------
        endpoint : str
            Base URL of the Hub, without a trailing ``/``.
        timeout_seconds : float
            Longest wait for a connection or an answer.
        user_agent : str
            ``User-Agent`` header of every request.
        transport : httpx2.BaseTransport | None
            Transport sending the requests, such as a mock in tests; the network by default.

        Raises
        ------
        ValueError
            If ``endpoint`` is empty or ``timeout_seconds`` is not positive.
        """
        if not endpoint:
            raise ValueError("endpoint must not be empty.")
        if timeout_seconds <= 0:
            raise ValueError(f"timeout_seconds must be positive. got {timeout_seconds}")
        self._endpoint: str = endpoint
        self._client: httpx2.Client = httpx2.Client(
            timeout=httpx2.Timeout(timeout_seconds),
            headers={"User-Agent": user_agent},
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close the connection pool."""
        self._client.close()

    def whoami(self, token: AccessToken) -> AccountIdentity:
        """
        Ask which account a token belongs to.

        Parameters
        ----------
        token : AccessToken
            Token asked about.

        Returns
        -------
        AccountIdentity
            Account and token as the Hub describes them.

        Raises
        ------
        TokenRejectedError
            If the Hub does not accept the token.
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub answers otherwise than expected.
        """
        response: httpx2.Response = self._send("GET", "/api/whoami-v2", token=token)
        if response.status_code == self.UNAUTHORIZED:
            raise TokenRejectedError("Hugging Face did not accept this token.")
        self._raise_unless_success(response)
        account: dict[str, object] = self._json_object(response)
        name: object = account.get("name")
        if not isinstance(name, str) or not name:
            raise HubResponseError("Hugging Face answered whoami without an account name.")
        full_name: object = account.get("fullname")
        access_token: dict[str, object] = self._object_of(self._object_of(account.get("auth")).get("accessToken"))
        token_name: object = access_token.get("displayName")
        token_role: object = access_token.get("role")
        return AccountIdentity(
            name=name,
            full_name=full_name if isinstance(full_name, str) and full_name else None,
            organizations=tuple(
                organization_name
                for organization in self._list_of(account.get("orgs"))
                if isinstance(organization_name := self._object_of(organization).get("name"), str)
            ),
            token_name=token_name if isinstance(token_name, str) and token_name else None,
            token_role=token_role if isinstance(token_role, str) and token_role else None,
        )

    def check_access(
        self, repository_id: str, repository_type: RepositoryType, token: AccessToken | None
    ) -> AccessCheck:
        """
        Whether a token may download the files of a repository.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        repository_type : RepositoryType
            Kind of repository.
        token : AccessToken | None
            Token sent; ``None`` to ask anonymously.

        Returns
        -------
        AccessCheck
            The answer, with the message of a refusal.

        Raises
        ------
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub answers otherwise than expected, such as a server error.
        """
        response: httpx2.Response = self._send(
            "GET", f"/api/{repository_type.api_collection}/{repository_id}/auth-check", token=token
        )
        if response.is_success:
            return AccessCheck(AccessOutcome.ALLOWED)
        error_code: str | None = response.headers.get(self.ERROR_CODE_HEADER)
        message: str = self._server_message(response)
        if error_code == self.GATED_CODE:
            return AccessCheck(AccessOutcome.GATED, message)
        if response.status_code == self.UNAUTHORIZED and message == self.INVALID_CREDENTIALS:
            return AccessCheck(AccessOutcome.TOKEN_REJECTED, message)
        if error_code == self.NOT_FOUND_CODE or response.status_code in (self.UNAUTHORIZED, self.NOT_FOUND):
            return AccessCheck(AccessOutcome.NOT_FOUND, message)
        raise HubResponseError(f"Hugging Face answered the access check with {response.status_code}: {message}")

    def gating(self, repository_id: str, repository_type: RepositoryType, token: AccessToken | None) -> Gating:
        """
        How a repository shares its files.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        repository_type : RepositoryType
            Kind of repository.
        token : AccessToken | None
            Token sent, so a private repository is visible to its members.

        Returns
        -------
        Gating
            ``UNKNOWN`` when the repository is not visible or the field is not recognized.

        Raises
        ------
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub answers with a server error or content that is not a JSON object.
        """
        response: httpx2.Response = self._send(
            "GET", f"/api/{repository_type.api_collection}/{repository_id}", token=token
        )
        if response.status_code >= self.SERVER_ERROR:
            self._raise_unless_success(response)
        if not response.is_success:
            return Gating.UNKNOWN
        return Gating.from_hub(self._json_object(response).get("gated"))

    def request_device_code(self, client_id: str, now: Callable[[], float]) -> BrowserLogin:
        """
        Start a browser login by asking the Hub for a code the user approves on the website.

        Parameters
        ----------
        client_id : str
            OAuth client of the login, the one of the Hugging Face CLI.
        now : Callable[[], float]
            Clock the deadline of the code is counted on.

        Returns
        -------
        BrowserLogin
            Codes, page, and polling schedule.

        Raises
        ------
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub refuses the request or answers otherwise than expected.
        """
        response: httpx2.Response = self._send("POST", "/oauth/device", data={"client_id": client_id})
        self._raise_unless_success(response)
        device: dict[str, object] = self._json_object(response)
        device_code: object = device.get("device_code")
        user_code: object = device.get("user_code")
        verification_uri: object = device.get("verification_uri")
        complete_uri: object = device.get("verification_uri_complete")
        if not isinstance(device_code, str) or not isinstance(user_code, str) or not isinstance(verification_uri, str):
            raise HubResponseError("Hugging Face answered the login request without its codes.")
        return BrowserLogin(
            user_code=user_code,
            verification_url=complete_uri if isinstance(complete_uri, str) and complete_uri else verification_uri,
            device_code=device_code,
            interval_seconds=self._seconds(device.get("interval"), self.DEFAULT_POLL_INTERVAL_SECONDS),
            deadline=now() + self._seconds(device.get("expires_in"), self.DEFAULT_CODE_LIFETIME_SECONDS),
        )

    def poll_device_token(self, login: BrowserLogin, client_id: str) -> DevicePoll:
        """
        Ask once whether the user approved a browser login.

        Parameters
        ----------
        login : BrowserLogin
            Login started with ``request_device_code``.
        client_id : str
            OAuth client the login was started with.

        Returns
        -------
        DevicePoll
            ``TRANSIENT`` for failures that do not end the login, such as an unreachable Hub or a server error.
        """
        try:
            response: httpx2.Response = self._send(
                "POST",
                "/oauth/token",
                data={"grant_type": self.DEVICE_GRANT_TYPE, "device_code": login.device_code, "client_id": client_id},
            )
            if response.status_code >= self.SERVER_ERROR:
                return DevicePoll(DevicePollStatus.TRANSIENT)
            answer: dict[str, object] = self._json_object(response)
        except (HubUnreachableError, HubResponseError) as error:
            return DevicePoll(DevicePollStatus.TRANSIENT, message=str(error))
        access_token: object = answer.get("access_token")
        if isinstance(access_token, str) and access_token:
            refresh_token: object = answer.get("refresh_token")
            expires_in: object = answer.get("expires_in")
            return DevicePoll(
                DevicePollStatus.GRANTED,
                TokenGrant(
                    access_token=AccessToken(access_token),
                    refresh_token=AccessToken(refresh_token)
                    if isinstance(refresh_token, str) and refresh_token
                    else None,
                    expires_in_seconds=expires_in if isinstance(expires_in, int) and expires_in > 0 else None,
                ),
            )
        error_code: object = answer.get("error")
        description: object = answer.get("error_description")
        if not isinstance(error_code, str):
            return DevicePoll(DevicePollStatus.TRANSIENT)
        message: str = f"{error_code}: {description}" if isinstance(description, str) else error_code
        return DevicePoll(self.POLL_STATUSES.get(error_code, DevicePollStatus.FAILED), message=message)

    def _send(
        self, method: str, path: str, *, token: AccessToken | None = None, data: dict[str, str] | None = None
    ) -> httpx2.Response:
        headers: dict[str, str] = {} if token is None else {"Authorization": f"Bearer {token.secret}"}
        try:
            return self._client.request(method, f"{self._endpoint}{path}", headers=headers, data=data)
        except httpx2.TransportError as error:
            raise HubUnreachableError(f"{self._endpoint} cannot be reached: {type(error).__name__}") from error
        except httpx2.HTTPError as error:
            raise HubResponseError(f"{self._endpoint} answered otherwise than expected: {error}") from error

    def _raise_unless_success(self, response: httpx2.Response) -> None:
        if not response.is_success:
            raise HubResponseError(
                f"Hugging Face answered {response.status_code} to {response.request.url.path}: "
                + self._server_message(response)
            )

    def _server_message(self, response: httpx2.Response) -> str:
        from_header: str | None = response.headers.get(self.ERROR_MESSAGE_HEADER)
        if from_header:
            return from_header
        try:
            payload: object = response.json()
        except ValueError:
            return ""
        error: object = self._object_of(payload).get("error")
        return error if isinstance(error, str) else ""

    @staticmethod
    def _json_object(response: httpx2.Response) -> dict[str, object]:
        try:
            payload: object = response.json()
        except ValueError as error:
            raise HubResponseError("Hugging Face answered with content that is not JSON.") from error
        json_object: dict[str, object] | None = HubApiClient._object_or_none(payload)
        if json_object is None:
            raise HubResponseError("Hugging Face answered with JSON that is not an object.")
        return json_object

    @staticmethod
    def _object_of(value: object) -> dict[str, object]:
        json_object: dict[str, object] | None = HubApiClient._object_or_none(value)
        return {} if json_object is None else json_object

    @staticmethod
    def _object_or_none(value: object) -> dict[str, object] | None:
        # JSON objects are parsed into dict[str, Any]; isinstance cannot narrow the item types.
        if not isinstance(value, dict):
            return None
        return {str(key): item for key, item in cast("dict[object, object]", value).items()}

    @staticmethod
    def _list_of(value: object) -> list[object]:
        return list(cast("list[object]", value)) if isinstance(value, list) else []

    @staticmethod
    def _seconds(value: object, default: float) -> float:
        if isinstance(value, int | float) and not isinstance(value, bool) and value > 0:
            return float(value)
        return default
