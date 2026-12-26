import hashlib
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, repr=False)
class AccessToken:
    """
    A Hugging Face access token, kept out of ``repr``, ``str``, and logs.

    Attributes
    ----------
    secret : str
        The token itself, e.g. ``"hf_..."``; read it only to hand it to the Hub.

    Raises
    ------
    ValueError
        If ``secret`` is empty or contains whitespace.
    """

    secret: str
    MASK: ClassVar[str] = "AccessToken(****)"

    def __post_init__(self) -> None:
        if not self.secret:
            raise ValueError("An access token must not be empty.")
        if any(character.isspace() for character in self.secret):
            raise ValueError("An access token must not contain whitespace.")

    @classmethod
    def parse(cls, text: str) -> "AccessToken":
        """
        Read a token pasted by the user, ignoring surrounding whitespace and line breaks.

        Parameters
        ----------
        text : str
            Pasted text.

        Returns
        -------
        AccessToken
            The token.

        Raises
        ------
        ValueError
            If nothing but whitespace was pasted, or whitespace is inside the token.
        """
        return cls(text.strip())

    @property
    def fingerprint(self) -> str:
        """
        Digest telling tokens apart in memory without keeping the token as a key.

        Returns
        -------
        str
            sha256 hex digest of the token.
        """
        return hashlib.sha256(self.secret.encode()).hexdigest()

    @property
    def is_organization_token(self) -> bool:
        """
        Whether this is a legacy organization token, which the Hub does not accept to log in.

        Returns
        -------
        bool
            True when the token starts with ``api_org``.
        """
        return self.secret.startswith("api_org")

    def __repr__(self) -> str:
        return self.MASK

    def __str__(self) -> str:
        return self.MASK
