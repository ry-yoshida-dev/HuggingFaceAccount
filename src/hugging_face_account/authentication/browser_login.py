from dataclasses import dataclass, field
from threading import Event
from typing import TYPE_CHECKING

import httpx2

from ..errors import (
    HubOfflineError,
    HubResponseError,
    HubUnreachableError,
    LoginCancelledError,
    LoginDeniedError,
    LoginExpiredError,
)

if TYPE_CHECKING:
    from huggingface_hub.utils._oauth_device import DeviceCodeInfo, OAuthTokenResponse


@dataclass(frozen=True, kw_only=True)
class BrowserLogin:
    """
    A browser login waiting for the user to approve its code on the Hugging Face website.

    Show ``verification_url`` (or the page and ``user_code``) to the user, then pass this object to
    ``HubAccount.finish_browser_login``. ``cancel`` may be called from any thread.

    The device code flow of ``hf auth login`` (RFC 8628) belongs to ``huggingface_hub`` and is private there; this
    class is the only place using it. It asks the endpoint of ``HF_ENDPOINT``, one per process.

    Attributes
    ----------
    user_code : str
        Code the website shows, so the user can tell the request is theirs.
    verification_url : str
        Page approving the code, with the code filled in when the Hub supports it.
    device : DeviceCodeInfo
        Answer of the Hub the token is polled with; kept out of ``repr`` as its device code yields the token once
        approved.

    Raises
    ------
    ValueError
        If a code or the URL is empty.
    """

    user_code: str
    verification_url: str
    device: "DeviceCodeInfo" = field(repr=False, compare=False)
    _cancellation: Event = field(default_factory=Event, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.user_code or not self.verification_url or not self.device["device_code"]:
            raise ValueError("user_code, verification_url, and the device code must not be empty.")

    @classmethod
    def request(cls) -> "BrowserLogin":
        """
        Ask the Hub for a code the user approves on the website.

        Returns
        -------
        BrowserLogin
            Code and page to show the user.

        Raises
        ------
        HubOfflineError
            If ``huggingface_hub`` is offline for the whole process.
        HubUnreachableError
            If the Hub cannot be reached.
        HubResponseError
            If the Hub refuses the request or answers otherwise than expected.
        """
        from huggingface_hub.errors import DeviceCodeError, OfflineModeIsEnabled
        from huggingface_hub.utils._oauth_device import request_device_code

        try:
            device: DeviceCodeInfo = request_device_code()
            return cls(
                user_code=device["user_code"], verification_url=device["verification_uri_complete"], device=device
            )
        except OfflineModeIsEnabled as error:
            raise HubOfflineError("huggingface_hub is offline (HF_HUB_OFFLINE), so the Hub is not asked.") from error
        except DeviceCodeError as error:
            if isinstance(error.__cause__, httpx2.TransportError):
                raise HubUnreachableError(
                    f"Hugging Face cannot be reached: {type(error.__cause__).__name__}"
                ) from error
            raise HubResponseError(f"Hugging Face refused the login request: {error}") from error
        except (KeyError, ValueError) as error:
            raise HubResponseError("Hugging Face answered the login request without its codes.") from error

    def wait_for_token(self) -> "OAuthTokenResponse":
        """
        Poll the Hub until the user approves the code; network failures and server errors do not end the wait.

        Returns
        -------
        OAuthTokenResponse
            The issued tokens in plain text; hand them to the token store only, never to ``print`` or a log.

        Raises
        ------
        HubOfflineError
            If ``huggingface_hub`` is offline for the whole process.
        LoginCancelledError
            If the login was cancelled, even when the user approved it meanwhile.
        LoginDeniedError
            If the user denied the request on the website.
        LoginExpiredError
            If the code expired before it was approved.
        HubResponseError
            If the Hub answers with an unexpected OAuth error.
        """
        from huggingface_hub.errors import DeviceCodeError, OAuthErrorCode, OfflineModeIsEnabled
        from huggingface_hub.utils._oauth_device import poll_device_token

        self.raise_if_cancelled()
        try:
            response: OAuthTokenResponse = poll_device_token(self.device, on_pending=self.raise_if_cancelled)
        except OfflineModeIsEnabled as error:
            raise HubOfflineError("huggingface_hub is offline (HF_HUB_OFFLINE), so the Hub is not asked.") from error
        except DeviceCodeError as error:
            match error.error_code:
                case OAuthErrorCode.ACCESS_DENIED:
                    raise LoginDeniedError("The login was denied on Hugging Face.") from error
                case OAuthErrorCode.EXPIRED_TOKEN:
                    raise LoginExpiredError("The login code expired. Log in again.") from error
                case _:
                    raise HubResponseError(f"Hugging Face ended the login: {error}") from error
        self.raise_if_cancelled()
        return response

    @property
    def is_cancelled(self) -> bool:
        """
        Whether ``cancel`` was called.

        Returns
        -------
        bool
            True once cancelled.
        """
        return self._cancellation.is_set()

    def cancel(self) -> None:
        """Stop waiting for the approval; a wait in progress ends when the Hub next answers, and stores nothing."""
        self._cancellation.set()

    def raise_if_cancelled(self) -> None:
        """
        End a cancelled wait; called between polls of the Hub.

        Raises
        ------
        LoginCancelledError
            If the login was cancelled.
        """
        if self.is_cancelled:
            raise LoginCancelledError("The login was cancelled.")
