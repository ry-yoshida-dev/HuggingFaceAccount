import os
from dataclasses import dataclass, field
from typing import ClassVar, override

from ..access_token import AccessToken
from ..credential import Credential
from ..token_store import TokenStore


@dataclass(frozen=True)
class EnvironmentCredential(Credential):
    """
    The token of an environment variable, else of the stored login, in the order ``huggingface_hub`` uses by default.

    For CI and containers, which pass secrets as environment variables. The variables are only read, at every
    request, never written.

    Attributes
    ----------
    DEFAULT_VARIABLE_NAMES : tuple[str, ...]
        Variables ``huggingface_hub`` reads, in its order.
    variable_names : tuple[str, ...]
        Variables read in order; the first non-empty one wins.
    store : TokenStore
        Stored login used when every variable is unset or empty.

    Raises
    ------
    ValueError
        If ``variable_names`` is empty or contains an empty name.
    """

    DEFAULT_VARIABLE_NAMES: ClassVar[tuple[str, ...]] = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")

    variable_names: tuple[str, ...] = DEFAULT_VARIABLE_NAMES
    store: TokenStore = field(default_factory=TokenStore)

    def __post_init__(self) -> None:
        if not self.variable_names or not all(self.variable_names):
            raise ValueError(f"variable_names must be non-empty names. got {self.variable_names}")

    @override
    def resolve(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        Resolve the token of the first set variable, else of the stored login.

        Parameters
        ----------
        is_refreshed : bool
            Whether a stored browser-login token close to expiry may be renewed over the network first.

        Returns
        -------
        AccessToken | None
            ``None`` when no variable is set and nobody is logged in.

        Raises
        ------
        ValueError
            If a variable holds whitespace inside the token.
        """
        from_environment: AccessToken | None = self._from_environment()
        return from_environment if from_environment is not None else self.store.read(is_refreshed=is_refreshed)

    @property
    @override
    def is_login_effective(self) -> bool:
        """
        Whether the stored login is used, as no variable is set.

        Returns
        -------
        bool
            False while a variable holds a token.
        """
        return self._from_environment() is None

    def _from_environment(self) -> AccessToken | None:
        for name in self.variable_names:
            value: str = os.environ.get(name, "").strip()
            if value:
                return AccessToken(value)
        return None
