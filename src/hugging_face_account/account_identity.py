from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class AccountIdentity:
    """
    The Hugging Face account a token belongs to, as ``whoami`` answers.

    Attributes
    ----------
    name : str
        User name, as in ``https://huggingface.co/<name>``.
    full_name : str | None
        Display name, when set.
    organizations : tuple[str, ...]
        Names of the organizations the account belongs to.
    token_name : str | None
        Name of the token on the website; ``None`` for tokens of a browser login.
    token_role : str | None
        Permission of the token, such as ``"read"``, ``"write"``, or ``"fineGrained"``.

    Raises
    ------
    ValueError
        If ``name`` is empty.
    """

    name: str
    full_name: str | None = None
    organizations: tuple[str, ...] = ()
    token_name: str | None = None
    token_role: str | None = None

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("name must not be empty.")

    @property
    def stored_token_name(self) -> str:
        """
        Name the token is stored under in the login, as ``hf auth login`` names it.

        Returns
        -------
        str
            ``token_name``, or ``oauth-<name>`` for a token of a browser login.
        """
        return self.token_name or f"oauth-{self.name}"
