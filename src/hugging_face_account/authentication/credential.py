from abc import ABC, abstractmethod

from .access_token import AccessToken


class Credential(ABC):
    """Where the settings take the access token sent to the Hub from."""

    @abstractmethod
    def resolve(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        Resolve the token to send now.

        Parameters
        ----------
        is_refreshed : bool
            Whether a stored browser-login token close to expiry may be renewed over the network first.

        Returns
        -------
        AccessToken | None
            ``None`` to send requests without a token.
        """

    @property
    @abstractmethod
    def is_login_effective(self) -> bool:
        """
        Whether logging in or out changes the token this credential resolves.

        Returns
        -------
        bool
            True when the token comes from the stored login.
        """
