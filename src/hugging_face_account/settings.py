from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .authentication import AccessToken, Credential, EnvironmentCredential
from .errors import HubOfflineError, SnapshotNotCachedError, UnsupportedEndpointError
from .keywords import DownloadKeywords, PretrainedKeywords
from .repository_id import RepositoryId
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
    behind the credential.

    What the libraries take per call, and what stays one per process:

    ================================  =====  ========  =========  =======================================
    Call                              token  endpoint  cache_dir  offline
    ================================  =====  ========  =========  =======================================
    ``hf_hub_download``               yes    yes       yes        yes (``local_files_only``)
    ``snapshot_download``             yes    yes       yes        yes (``local_files_only``)
    ``HfApi``                         yes    yes       no         no: refused by ``api`` while offline
    ``from_pretrained``               yes    no        yes        yes, best with ``pretrained_location``
    ================================  =====  ========  =========  =======================================

    Attributes
    ----------
    credential : Credential
        Where the token comes from; by default ``HF_TOKEN`` or ``HUGGING_FACE_HUB_TOKEN``, else the stored login of
        ``hf auth login``, as ``huggingface_hub`` itself resolves it.
    endpoint : str | None
        Base URL of the Hub, such as a mirror, without a trailing ``/``; ``None`` for the one of ``HF_ENDPOINT``,
        ``https://huggingface.co`` by default.
    cache_directory : Path | None
        Hugging Face cache downloads are kept in; ``None`` for the one of ``HF_HUB_CACHE``, shared with
        ``transformers`` and the CLI.
    is_offline : bool
        Whether only the cache is read and no request is sent.

    Raises
    ------
    ValueError
        If ``endpoint`` is not an absolute HTTP(S) URL.
    """

    credential: Credential = field(default_factory=EnvironmentCredential)
    endpoint: str | None = None
    cache_directory: Path | None = None
    is_offline: bool = False

    def __post_init__(self) -> None:
        if self.endpoint is not None:
            parts = urlsplit(self.endpoint)
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise ValueError(f"endpoint must be an absolute HTTP(S) URL. got {self.endpoint!r}")
            object.__setattr__(self, "endpoint", self.endpoint.rstrip("/"))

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

    def token(self) -> AccessToken | None:
        """
        Resolve the token the settings send now.

        A stored browser-login token close to expiry is renewed first, unless the settings are offline.

        Returns
        -------
        AccessToken | None
            ``None`` when requests go without a token.
        """
        return self.credential.resolve(is_refreshed=not self.is_offline)

    def with_offline(self, is_offline: bool) -> "HubSettings":
        """
        Copy the settings, offline or online.

        Parameters
        ----------
        is_offline : bool
            Whether only the cache is read.

        Returns
        -------
        HubSettings
            A copy; these settings are left unchanged.
        """
        return replace(self, is_offline=is_offline)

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
            cache_dir=self.cache_directory,
            local_files_only=self.is_offline,
        )

    def pretrained_keywords(self) -> PretrainedKeywords:
        """
        Arguments of ``from_pretrained`` of ``transformers``.

        Offline, ``local_files_only`` keeps the files from being downloaded, but ``transformers`` may still start a
        background request converting a checkpoint cached only as ``pytorch_model.bin`` to safetensors; pass
        ``pretrained_location`` as the model to send no request at all.

        Returns
        -------
        PretrainedKeywords
            ``token``, ``cache_dir``, and ``local_files_only``.

        Raises
        ------
        UnsupportedEndpointError
            If ``endpoint`` differs from the one of ``HF_ENDPOINT``, which ``transformers`` would use instead.
        """
        if self.endpoint is not None:
            from huggingface_hub import constants

            if self.endpoint != constants.ENDPOINT.rstrip("/"):
                raise UnsupportedEndpointError(
                    f"transformers downloads from {constants.ENDPOINT}, set by HF_ENDPOINT before huggingface_hub "
                    + f"is imported, and cannot use {self.endpoint} per call."
                )
        return PretrainedKeywords(
            token=self._token_argument(),
            cache_dir=self.cache_directory,
            local_files_only=self.is_offline,
        )

    def pretrained_location(self, name_or_path: str, *, revision: str | None = None) -> str:
        """
        Choose what to pass as the model to ``from_pretrained``.

        Offline, a repository id becomes its snapshot folder in the cache, so ``transformers`` loads a local folder
        and sends no request at all; online, or for a path that exists, ``name_or_path`` is returned unchanged.

        Parameters
        ----------
        name_or_path : str
            Repository id, such as ``"facebook/sam3"``, or a local folder.
        revision : str | None
            Branch, tag, or commit hash of the repository; ``None`` for ``main``.

        Returns
        -------
        str
            Repository id or folder.

        Raises
        ------
        ValueError
            If ``name_or_path`` is empty.
        SnapshotNotCachedError
            If the settings are offline and the revision is not completely in the cache.
        """
        if not name_or_path:
            raise ValueError("name_or_path must not be empty.")
        if not self.is_offline or Path(name_or_path).exists():
            return name_or_path
        return str(self.local_snapshot(name_or_path, revision=revision))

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
        RepositoryId.validate(repository_id)
        import huggingface_hub
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            folder: str = huggingface_hub.snapshot_download(
                repository_id,
                repo_type=repository_type.value,
                revision=revision,
                cache_dir=self.cache_directory,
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

    def _token_argument(self) -> str | bool:
        token: AccessToken | None = self.token()
        return False if token is None else token.secret
