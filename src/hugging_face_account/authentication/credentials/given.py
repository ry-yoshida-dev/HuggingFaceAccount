from dataclasses import dataclass
from typing import override

from ..access_token import AccessToken
from ..credential import Credential


@dataclass(frozen=True)
class GivenCredential(Credential):
    """
    A token the program holds, e.g. from its own secret storage; the stored login and ``HF_TOKEN`` are ignored.

    Attributes
    ----------
    token : AccessToken
        Token sent with every request.
    """

    token: AccessToken

    @override
    def resolve(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        Return the given token.

        Parameters
        ----------
        is_refreshed : bool
            Unused; a given token is never renewed.

        Returns
        -------
        AccessToken | None
            ``token``.
        """
        del is_refreshed
        return self.token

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
