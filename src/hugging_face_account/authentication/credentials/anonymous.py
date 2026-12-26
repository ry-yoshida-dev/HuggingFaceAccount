from dataclasses import dataclass
from typing import override

from ..access_token import AccessToken
from ..credential import Credential


@dataclass(frozen=True)
class AnonymousCredential(Credential):
    """No token: requests are sent anonymously, even when a login is stored or ``HF_TOKEN`` is set."""

    @override
    def resolve(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        No token.

        Parameters
        ----------
        is_refreshed : bool
            Unused.

        Returns
        -------
        AccessToken | None
            Always ``None``.
        """
        del is_refreshed
        return None

    @property
    @override
    def is_login_effective(self) -> bool:
        """
        A login is never used.

        Returns
        -------
        bool
            Always False.
        """
        return False
