from dataclasses import dataclass, field

from .access_token import AccessToken


@dataclass(frozen=True, kw_only=True)
class TokenGrant:
    """
    Token the Hub issued at the end of a browser login.

    Attributes
    ----------
    access_token : AccessToken
        Token sent with requests.
    refresh_token : AccessToken | None
        Token renewing ``access_token`` before it expires; ``None`` when the Hub issued none.
    expires_in_seconds : int | None
        Lifetime of ``access_token``; ``None`` when the Hub did not tell.

    Raises
    ------
    ValueError
        If ``expires_in_seconds`` is not positive.
    """

    access_token: AccessToken
    refresh_token: AccessToken | None = field(default=None, repr=False)
    expires_in_seconds: int | None = None

    def __post_init__(self) -> None:
        if self.expires_in_seconds is not None and self.expires_in_seconds <= 0:
            raise ValueError(f"expires_in_seconds must be positive. got {self.expires_in_seconds}")
