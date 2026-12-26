from dataclasses import dataclass
from pathlib import Path

from .authentication import (
    AnonymousCredential,
    Credential,
    CredentialSource,
    EnvironmentCredential,
    StoredCredential,
)
from .settings import HubSettings


@dataclass(frozen=True, kw_only=True)
class HubConfig:
    """
    ``HubSettings`` in the shape of a configuration file section, built by any dataclass builder.

    Every field is a plain value a YAML file holds (the credential source by its enum value, the cache directory as a
    string, ``null`` for absent values), so the section maps one-to-one onto the fields, e.g. with
    ``DictConfigHandler(cfg=cfg).build_dataclass(HubConfig, key="hub")``. No token can be written in it: the
    configuration names where the token comes from, and a token the program holds is passed to ``to_settings``.

    Attributes
    ----------
    credential : CredentialSource
        Where the token comes from; by default an environment variable, else the stored login.
    token_variable_names : tuple[str, ...]
        Environment variables read in order with ``credential`` ``ENVIRONMENT``, e.g. a variable a CI secret is
        exposed as; ignored by the other sources.
    endpoint : str | None
        Base URL of the Hub, such as a mirror; ``None`` for the one of ``HF_ENDPOINT``.
    cache_directory : str | None
        Hugging Face cache downloads are kept in; ``None`` for the one of ``HF_HUB_CACHE``.
    is_offline : bool
        Whether only the cache is read and no request is sent.

    Raises
    ------
    ValueError
        If ``endpoint`` is not an absolute HTTP(S) URL, ``cache_directory`` is blank, or ``token_variable_names`` is
        empty or contains an empty name.
    """

    credential: CredentialSource = CredentialSource.ENVIRONMENT
    token_variable_names: tuple[str, ...] = EnvironmentCredential.DEFAULT_VARIABLE_NAMES
    endpoint: str | None = None
    cache_directory: str | None = None
    is_offline: bool = False

    def __post_init__(self) -> None:
        if self.cache_directory is not None and not self.cache_directory.strip():
            raise ValueError("cache_directory must not be blank; use None for the default cache.")
        _ = self.to_settings()

    def to_settings(self, credential: Credential | None = None) -> HubSettings:
        """
        Build the settings of this configuration.

        Parameters
        ----------
        credential : Credential | None
            Credential taking the place of ``credential``, e.g. ``GivenCredential(AccessToken.parse(secret))`` for a
            token from the program's secret storage; None takes the configured source.

        Returns
        -------
        HubSettings
            Settings with the credential, endpoint, cache directory, and offline mode of the configuration.
        """
        return HubSettings(
            credential=self._configured_credential() if credential is None else credential,
            endpoint=self.endpoint,
            cache_directory=None if self.cache_directory is None else Path(self.cache_directory),
            is_offline=self.is_offline,
        )

    def _configured_credential(self) -> Credential:
        match self.credential:
            case CredentialSource.ENVIRONMENT:
                return EnvironmentCredential(variable_names=self.token_variable_names)
            case CredentialSource.STORED:
                return StoredCredential()
            case CredentialSource.ANONYMOUS:
                return AnonymousCredential()
