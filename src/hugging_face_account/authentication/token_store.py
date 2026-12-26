from dataclasses import dataclass
from pathlib import Path

from .access_token import AccessToken


@dataclass(frozen=True)
class TokenStore:
    """
    The login stored where ``hf auth login`` stores it, shared with the Hugging Face CLI and libraries.

    The active token is in ``HF_TOKEN_PATH`` (``~/.cache/huggingface/token`` by default) and every logged-in token,
    with the refresh token of a browser login, in ``stored_tokens`` beside it. Those locations are fixed by
    ``huggingface_hub`` when it is imported, from ``HF_HOME`` or ``HF_TOKEN_PATH``, so they are one per process.
    The file format belongs to ``huggingface_hub``, so it is read and written through its private helpers, which the
    locked version pins; this class is the only place using them.
    """

    @property
    def token_path(self) -> Path:
        """
        File holding the active token.

        Returns
        -------
        Path
            ``huggingface_hub.constants.HF_TOKEN_PATH``.
        """
        from huggingface_hub import constants

        return Path(constants.HF_TOKEN_PATH)

    def read(self, *, is_refreshed: bool) -> AccessToken | None:
        """
        Read the active token of the stored login.

        Parameters
        ----------
        is_refreshed : bool
            Whether a browser-login token close to expiry may be renewed first, as ``huggingface_hub`` does; renewing
            asks the endpoint of ``HF_ENDPOINT`` and rewrites the stored login. Pass False to never use the network.

        Returns
        -------
        AccessToken | None
            ``None`` when nobody is logged in.
        """
        from huggingface_hub.utils import _auth  # pyright: ignore[reportPrivateUsage]

        secret: str | None = (
            _auth._get_token_from_file_refreshed()  # pyright: ignore[reportPrivateUsage]
            if is_refreshed
            else _auth._get_token_from_file()  # pyright: ignore[reportPrivateUsage]
        )
        return None if secret is None else AccessToken(secret)

    def save(
        self,
        token: AccessToken,
        name: str,
        *,
        refresh_token: AccessToken | None = None,
        expires_at: int | None = None,
    ) -> None:
        """
        Store a token under a name and make it the active one, as ``hf auth login`` does, without git credentials.

        Parameters
        ----------
        token : AccessToken
            Token checked with the Hub.
        name : str
            Name of the token in the stored login, such as its display name on the website.
        refresh_token : AccessToken | None
            Refresh token of a browser login.
        expires_at : int | None
            Unix time at which ``token`` expires.

        Raises
        ------
        ValueError
            If ``name`` is empty.
        """
        if not name.strip():
            raise ValueError("name must not be empty.")
        from huggingface_hub import _login  # pyright: ignore[reportPrivateUsage]
        from huggingface_hub.utils import _auth  # pyright: ignore[reportPrivateUsage]

        _auth._save_token(  # pyright: ignore[reportPrivateUsage]
            token=token.secret,
            token_name=name,
            refresh_token=None if refresh_token is None else refresh_token.secret,
            expires_at=expires_at,
        )
        _login._set_active_token(token_name=name, add_to_git_credential=False)  # pyright: ignore[reportPrivateUsage]

    def remove_active(self) -> bool:
        """
        Remove the active token, as ``hf auth logout`` does for it, leaving the other stored tokens and git untouched.

        Returns
        -------
        bool
            False when no token was active.
        """
        active: AccessToken | None = self.read(is_refreshed=False)
        if active is None:
            return False
        from huggingface_hub import _login  # pyright: ignore[reportPrivateUsage]
        from huggingface_hub.utils import _auth  # pyright: ignore[reportPrivateUsage]

        names: list[str] = [name for name, stored in _auth.get_stored_tokens().items() if stored == active.secret]
        for name in names:
            _login._logout_from_token(name)  # pyright: ignore[reportPrivateUsage]
        self.token_path.unlink(missing_ok=True)
        return True
