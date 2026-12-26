from dataclasses import dataclass, field
from typing import override

from ..access_token import AccessToken
from ..credential import Credential
from ..token_store import TokenStore


@dataclass(frozen=True)
class StoredCredential(Credential):
    """
    The token of the stored login, made by ``hf auth login`` or ``HubAccount``; ``HF_TOKEN`` is ignored.

    Attributes
    ----------
    store : TokenStore
        Stored login read on every request, so a login or logout takes effect at once.
    """

    store: TokenStore = field(default_factory=TokenStore)

    @override
    def resolve(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        Read the active token of the stored login.

        Parameters
        ----------
        is_refreshed : bool
            Whether a browser-login token close to expiry may be renewed over the network first.

        Returns
        -------
        AccessToken | None
            ``None`` when nobody is logged in.
        """
        return self.store.read(is_refreshed=is_refreshed)

    @property
    @override
    def is_login_effective(self) -> bool:
        """
        The stored login is always used.

        Returns
        -------
        bool
            Always True.
        """
        return True
