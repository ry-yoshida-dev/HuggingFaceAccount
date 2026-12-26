import os
from enum import Enum

from .access_token import AccessToken
from .token_store import TokenStore


class CredentialSource(Enum):
    """
    Where the token sent to the Hub comes from, as written in a configuration file.

    A configuration names only a source, never a token, so that secrets stay out of files; a token the program holds
    is given in code with ``HubSettings.with_token``.

    Attributes
    ----------
    ENVIRONMENT
        The first set of the token environment variables, else the stored login, in the order ``huggingface_hub``
        uses by default. For CI and containers, which pass secrets as environment variables; the variables are only
        read, at every request, never written.
    STORED
        The stored login of ``hf auth login`` or ``HubAccount``; the environment variables are ignored.
    ANONYMOUS
        No token: requests are sent anonymously, even when a login is stored or ``HF_TOKEN`` is set.
    """

    ENVIRONMENT = "environment"
    STORED = "stored"
    ANONYMOUS = "anonymous"

    def resolve(self, variable_names: tuple[str, ...], store: TokenStore, *, is_refreshed: bool) -> AccessToken | None:
        """
        Resolve the token this source gives now.

        Parameters
        ----------
        variable_names : tuple[str, ...]
            Environment variables read in order by ``ENVIRONMENT``; the first non-empty one wins.
        store : TokenStore
            Stored login read by ``STORED``, and by ``ENVIRONMENT`` when every variable is unset or empty.
        is_refreshed : bool
            Whether a stored browser-login token close to expiry may be renewed over the network first.

        Returns
        -------
        AccessToken | None
            ``None`` to send requests without a token.

        Raises
        ------
        ValueError
            If a variable holds whitespace inside the token.
        """
        match self:
            case CredentialSource.ENVIRONMENT:
                from_environment: AccessToken | None = self._from_environment(variable_names)
                return from_environment if from_environment is not None else store.read(is_refreshed=is_refreshed)
            case CredentialSource.STORED:
                return store.read(is_refreshed=is_refreshed)
            case CredentialSource.ANONYMOUS:
                return None

    def is_login_effective(self, variable_names: tuple[str, ...]) -> bool:
        """
        Whether logging in or out changes the token this source gives.

        Parameters
        ----------
        variable_names : tuple[str, ...]
            Environment variables read by ``ENVIRONMENT``.

        Returns
        -------
        bool
            True for ``STORED``, and for ``ENVIRONMENT`` while no variable holds a token.
        """
        match self:
            case CredentialSource.ENVIRONMENT:
                return self._from_environment(variable_names) is None
            case CredentialSource.STORED:
                return True
            case CredentialSource.ANONYMOUS:
                return False

    @staticmethod
    def _from_environment(variable_names: tuple[str, ...]) -> AccessToken | None:
        for name in variable_names:
            value: str = os.environ.get(name, "").strip()
            if value:
                return AccessToken(value)
        return None
