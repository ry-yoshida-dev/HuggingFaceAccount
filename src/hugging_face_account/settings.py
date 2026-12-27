from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar
from urllib.parse import urlsplit

from .authentication import AccessToken, CredentialSource, TokenStore
from .errors import HubOfflineError, SnapshotNotCachedError, UnsupportedEndpointError
from .keywords import DownloadKeywords, PretrainedKeywords
from .repository_id_validator import RepositoryIdValidator
from .repository_type import RepositoryType

if TYPE_CHECKING:
    from huggingface_hub import HfApi


@dataclass(frozen=True, kw_only=True)
class HubSettings:
    """
    How a program reaches the Hugging Face Hub, passed to each call instead of set in the environment.

    Nothing here writes ``os.environ`` or the module constants of ``huggingface_hub``, so settings of different
    tokens, caches, or offline modes are used side by side in one process. Every argument object gives the token as
    a string or ``False``, never ``None``, so the libraries never fall back to ``HF_TOKEN`` or the stored login
    behind the settings.

    Every field is a plain value a YAML file holds (the credential source by its enum value, ``null`` for absent
    values), so a configuration file section maps one-to-one onto the fields, e.g. with
    ``DictConfigHandler(cfg=cfg).build_dataclass(HubSettings, key="hub")``. No token can be written in it: the
    configuration names where the token comes from, and a token the program holds is given with ``with_token``,
    which is kept out of ``repr`` and of every configuration.

    What the libraries take per call, and what stays one per process:

    ================================  =====  ========  =========  =======================================
    Call                              token  endpoint  cache_dir  offline
    ================================  =====  ========  =========  =======================================
    ``hf_hub_download``               yes    yes       yes        yes (``local_files_only``)
    ``snapshot_download``             yes    yes       yes        yes (``local_files_only``)
    ``HfApi``                         yes    yes       no         no: refused by ``api`` while offline
    ``from_pretrained``               yes    no        yes        yes, from ``pretrained_keywords``
    ================================  =====  ========  =========  =======================================

    Attributes
    ----------
    DEFAULT_TOKEN_VARIABLE_NAMES : tuple[str, ...]
        Variables ``huggingface_hub`` reads, in its order.
    credential : CredentialSource
        Where the token comes from; by default ``HF_TOKEN`` or ``HUGGING_FACE_HUB_TOKEN``, else the stored login of
        ``hf auth login``, as ``huggingface_hub`` itself resolves it. A token given with ``with_token`` replaces it.
    token_variable_names : tuple[str, ...]
        Environment variables read in order with ``credential`` ``ENVIRONMENT``, e.g. a variable a CI secret is
        exposed as; ignored by the other sources.
    endpoint : str | None
        Base URL of the Hub, such as a mirror, without a trailing ``/``; ``None`` for the one of ``HF_ENDPOINT``,
        ``https://huggingface.co`` by default.
    cache_directory : str | None
        Hugging Face cache downloads are kept in; ``None`` for the one of ``HF_HUB_CACHE``, shared with
        ``transformers`` and the CLI.
    is_offline : bool
        Whether only caches are read and no request is sent, by every download these settings drive.

    Raises
    ------
    ValueError
        If ``endpoint`` is not an absolute HTTP(S) URL, ``cache_directory`` is blank, or ``token_variable_names`` is
        empty or contains an empty name.
    """

    DEFAULT_TOKEN_VARIABLE_NAMES: ClassVar[tuple[str, ...]] = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")

    credential: CredentialSource = CredentialSource.ENVIRONMENT
    token_variable_names: tuple[str, ...] = DEFAULT_TOKEN_VARIABLE_NAMES
    endpoint: str | None = None
    cache_directory: str | None = None
    is_offline: bool = False
    # A token the program holds, set only by ``with_token`` on a copy, which shadows this class-level default. It is
    # not a dataclass field, so no constructor, configuration, ``repr``, comparison, or serialization carries it.
    _given_token: ClassVar[AccessToken | None] = None

    def __post_init__(self) -> None:
        if self.endpoint is not None:
            parts = urlsplit(self.endpoint)
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise ValueError(f"endpoint must be an absolute HTTP(S) URL. got {self.endpoint!r}")
            object.__setattr__(self, "endpoint", self.endpoint.rstrip("/"))
        if self.cache_directory is not None and not self.cache_directory.strip():
            raise ValueError("cache_directory must not be blank; use None for the default cache.")
        if not self.token_variable_names or not all(self.token_variable_names):
            raise ValueError(f"token_variable_names must be non-empty names. got {self.token_variable_names}")

    @property
    def resolved_endpoint(self) -> str:
        """
        Base URL requests go to.

        Returns
        -------
        str
            ``endpoint``, or the one ``huggingface_hub`` read from ``HF_ENDPOINT`` when it was imported.
        """
        if self.endpoint is not None:
            return self.endpoint
        from huggingface_hub import constants

        return constants.ENDPOINT.rstrip("/")

    @property
    def cache_path(self) -> Path | None:
        """
        Hugging Face cache downloads are kept in, as a path.

        Returns
        -------
        Path | None
            ``cache_directory`` with ``~`` expanded, or ``None`` for the one of ``HF_HUB_CACHE``.
        """
        return None if self.cache_directory is None else Path(self.cache_directory).expanduser()

    @property
    def is_login_effective(self) -> bool:
        """
        Whether logging in or out changes the token these settings send.

        Returns
        -------
        bool
            False for a token given with ``with_token``, otherwise as ``credential`` tells.
        """
        return self._given_token is None and self.credential.is_login_effective(self.token_variable_names)

    def token(self) -> AccessToken | None:
        """
        Resolve the token the settings send now.

        A token given with ``with_token`` is sent as it is; otherwise ``credential`` is read, renewing a stored
        browser-login token close to expiry first, unless the settings are offline.

        Returns
        -------
        AccessToken | None
            ``None`` when requests go without a token.

        Raises
        ------
        ValueError
            If a token environment variable holds whitespace inside the token.
        """
        if self._given_token is not None:
            return self._given_token
        return self.credential.resolve(self.token_variable_names, TokenStore(), is_refreshed=not self.is_offline)

    def with_token(self, token: AccessToken) -> "HubSettings":
        """
        Copy the settings, sending a token the program holds, e.g. from its own secret storage.

        The stored login and the environment variables are then ignored, and logging in or out changes nothing. The
        token is not a field: it stays out of ``repr``, comparisons, and anything written from the fields, so the copy
        compares equal to these settings, and ``dataclasses.replace`` of the copy drops it; copy with
        ``with_offline``, or call ``with_token`` again.

        Parameters
        ----------
        token : AccessToken
            Token sent with every request.

        Returns
        -------
        HubSettings
            A copy; these settings are left unchanged.
        """
        copy: HubSettings = replace(self)
        object.__setattr__(copy, "_given_token", token)
        return copy

    def with_offline(self, is_offline: bool) -> "HubSettings":
        """
        Copy the settings, offline or online, keeping a token given with ``with_token``.

        Parameters
        ----------
        is_offline : bool
            Whether only caches are read.

        Returns
        -------
        HubSettings
            A copy; these settings are left unchanged.
        """
        copy: HubSettings = replace(self, is_offline=is_offline)
        object.__setattr__(copy, "_given_token", self._given_token)
        return copy

    def download_keywords(self) -> DownloadKeywords:
        """
        Arguments of ``hf_hub_download`` and ``snapshot_download``.

        Returns
        -------
        DownloadKeywords
            ``token``, ``endpoint``, ``cache_dir``, and ``local_files_only``.
        """
        return DownloadKeywords(
            token=self._token_argument(),
            endpoint=self.endpoint,
            cache_dir=self.cache_path,
            local_files_only=self.is_offline,
        )

    def pretrained_keywords(self, name_or_path: str, *, revision: str | None = None) -> PretrainedKeywords:
        """
        Every argument of ``from_pretrained`` of ``transformers`` these settings decide, the location included.

        A path naming an existing folder is loaded from that folder. Offline, a repository id becomes its snapshot
        folder in the cache, so ``transformers`` loads a local folder and sends no request at all, not even the
        background request converting a checkpoint cached only as ``pytorch_model.bin`` to safetensors. Online, the
        repository id is passed with ``revision``. A local folder or cached snapshot resolves no token, so no stored
        login is read or refreshed; ``token`` is then ``False``.

        Parameters
        ----------
        name_or_path : str
            Repository id, such as ``"facebook/sam3"``, or a local folder.
        revision : str | None
            Branch, tag, or commit hash of the repository; ``None`` for ``main``. Not used for local folders.

        Returns
        -------
        PretrainedKeywords
            ``pretrained_model_name_or_path``, ``revision``, ``token``, ``cache_dir``, and ``local_files_only``, to
            unpack into ``from_pretrained``.

        Raises
        ------
        ValueError
            If ``name_or_path`` or ``revision`` is blank.
        SnapshotNotCachedError
            If the settings are offline and the revision is not completely in the cache.
        UnsupportedEndpointError
            If a repository is downloaded online while ``endpoint`` differs from the one of ``HF_ENDPOINT``, which
            ``transformers`` would use instead.
        """
        if not name_or_path.strip():
            raise ValueError("name_or_path must not be blank.")
        if revision is not None and not revision.strip():
            raise ValueError("revision must not be blank; use None for main.")
        folder: Path = Path(name_or_path).expanduser()
        location: str
        if folder.is_dir():
            location = str(folder)
        elif self.is_offline:
            location = str(self.local_snapshot(name_or_path, revision=revision))
        else:
            self._require_transformers_endpoint()
            return PretrainedKeywords(
                pretrained_model_name_or_path=name_or_path,
                revision=revision or "main",
                token=self._token_argument(),
                cache_dir=self.cache_path,
                local_files_only=False,
            )
        # Only local files are read, so no token is resolved: no stored login is read or refreshed.
        return PretrainedKeywords(
            pretrained_model_name_or_path=location,
            revision="main",
            token=False,
            cache_dir=self.cache_path,
            local_files_only=True,
        )

    def local_snapshot(
        self,
        repository_id: str,
        *,
        revision: str | None = None,
        repository_type: RepositoryType = RepositoryType.MODEL,
    ) -> Path:
        """
        Folder of a repository revision in the cache, found without any request, whether online or offline.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        revision : str | None
            Branch, tag, or commit hash; ``None`` for ``main``.
        repository_type : RepositoryType
            Kind of repository.

        Returns
        -------
        Path
            Snapshot folder.

        Raises
        ------
        ValueError
            If ``repository_id`` is not a valid repository id.
        SnapshotNotCachedError
            If the revision is not in the cache, or only a part of it was downloaded.
        """
        RepositoryIdValidator.validate(repository_id)
        import huggingface_hub
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            folder: str = huggingface_hub.snapshot_download(
                repository_id,
                repo_type=repository_type.value,
                revision=revision,
                cache_dir=self.cache_path,
                local_files_only=True,
            )
        except LocalEntryNotFoundError as error:
            raise SnapshotNotCachedError(
                f"{repository_id}@{revision or 'main'} is not completely in the Hugging Face cache."
            ) from error
        return Path(folder)

    def api(self, *, library_name: str | None = None, library_version: str | None = None) -> "HfApi":
        """
        Client of the Hub API with the token and endpoint of the settings.

        Use it for repository management, such as ``create_repo`` and ``create_commit``; download with
        ``download_keywords``, which carries the cache directory and offline mode that ``HfApi`` does not.

        Parameters
        ----------
        library_name : str | None
            Name of the calling library, sent in the user agent.
        library_version : str | None
            Version of the calling library, sent in the user agent.

        Returns
        -------
        HfApi
            A new client.

        Raises
        ------
        HubOfflineError
            If the settings are offline, as every method of ``HfApi`` sends requests.
        """
        if self.is_offline:
            raise HubOfflineError("HfApi sends requests, and the settings are offline.")
        from huggingface_hub import HfApi

        return HfApi(
            endpoint=self.endpoint,
            token=self._token_argument(),
            library_name=library_name,
            library_version=library_version,
        )

    def _require_transformers_endpoint(self) -> None:
        if self.endpoint is None:
            return
        from huggingface_hub import constants

        if self.endpoint != constants.ENDPOINT.rstrip("/"):
            raise UnsupportedEndpointError(
                f"transformers downloads from {constants.ENDPOINT}, set by HF_ENDPOINT before huggingface_hub "
                + f"is imported, and cannot use {self.endpoint} per call."
            )

    def _token_argument(self) -> str | bool:
        token: AccessToken | None = self.token()
        return False if token is None else token.secret
