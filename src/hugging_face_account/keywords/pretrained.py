from pathlib import Path
from typing import TypedDict


class PretrainedKeywords(TypedDict):
    """
    Every argument of ``from_pretrained`` of ``transformers`` that ``HubSettings`` decides, the location included.

    Unpack them into the call, ``AutoModel.from_pretrained(**keywords)``. They have no endpoint, as ``transformers``
    reads it only from ``HF_ENDPOINT``.

    Attributes
    ----------
    pretrained_model_name_or_path : str
        Repository id, or a local folder: the folder given, or the cached snapshot of the repository when offline.
    revision : str
        Branch, tag, or commit hash of the repository; ``main`` for local folders, where it is not used.
    token : str | bool
        Token to send, or ``False`` to send none.
    cache_dir : Path | None
        Hugging Face cache; ``None`` for the one of ``HF_HUB_CACHE``.
    local_files_only : bool
        Whether only local files are read, without any request: offline, or for a local folder.
    """

    pretrained_model_name_or_path: str
    revision: str
    token: str | bool
    cache_dir: Path | None
    local_files_only: bool
