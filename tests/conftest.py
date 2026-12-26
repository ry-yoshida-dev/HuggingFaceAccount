from pathlib import Path

import pytest
from huggingface_hub import constants
from huggingface_hub.utils import _auth  # pyright: ignore[reportPrivateUsage]

TOKEN_VARIABLES: tuple[str, ...] = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_OIDC_RESOURCE", "HF_OIDC_ID_TOKEN")


@pytest.fixture(autouse=True)
def isolated_login(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the stored login to a temporary folder and hide tokens of the environment, so no real token is read."""
    login_directory: Path = tmp_path / "login"
    monkeypatch.setattr(constants, "HF_TOKEN_PATH", str(login_directory / "token"))
    monkeypatch.setattr(constants, "HF_STORED_TOKENS_PATH", str(login_directory / "stored_tokens"))
    monkeypatch.setattr(_auth, "_OAUTH_REFRESH_CACHE", None)
    for name in TOKEN_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return login_directory
