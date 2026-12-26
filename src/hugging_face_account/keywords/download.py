from pathlib import Path
from typing import TypedDict


class DownloadKeywords(TypedDict):
    """
    Keyword arguments of ``huggingface_hub.hf_hub_download`` and ``snapshot_download`` taken from ``HubSettings``.

    Unpack them into the call, ``hf_hub_download(repo_id=..., filename=..., **keywords)``; type checkers check each
    key against the signature of the function.

    Attributes
    ----------
    token : str | bool
        Token to send, or ``False`` to send none; never ``None``, so ``HF_TOKEN`` and the stored login are not
        consulted behind the settings.
    endpoint : str | None
        Hub to download from; ``None`` for the one of ``HF_ENDPOINT``.
    cache_dir : Path | None
        Hugging Face cache; ``None`` for the one of ``HF_HUB_CACHE``.
    local_files_only : bool
        Whether only the cache is read, without any request.
    """

    token: str | bool
    endpoint: str | None
    cache_dir: Path | None
    local_files_only: bool
