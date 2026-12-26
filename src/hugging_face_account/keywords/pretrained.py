from pathlib import Path
from typing import TypedDict


class PretrainedKeywords(TypedDict):
    """
    Keyword arguments of ``from_pretrained`` of ``transformers`` taken from ``HubSettings``.

    Unpack them into the call, ``AutoModel.from_pretrained(location, revision=..., **keywords)``. They have no
    endpoint, as ``transformers`` reads it only from ``HF_ENDPOINT``.

    Attributes
    ----------
    token : str | bool
        Token to send, or ``False`` to send none.
    cache_dir : Path | None
        Hugging Face cache; ``None`` for the one of ``HF_HUB_CACHE``.
    local_files_only : bool
        Whether only the cache is read.
    """

    token: str | bool
    cache_dir: Path | None
    local_files_only: bool
