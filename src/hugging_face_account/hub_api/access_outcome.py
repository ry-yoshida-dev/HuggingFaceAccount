from enum import Enum


class AccessOutcome(Enum):
    """
    Answer of the ``auth-check`` route of the Hub API.

    Attributes
    ----------
    ALLOWED : str
        The files can be downloaded with the token sent, or without one.
    GATED : str
        The repository is shared on request and the token sent, if any, may not download it.
    NOT_FOUND : str
        The repository does not exist or is private and not visible with the token sent.
    TOKEN_REJECTED : str
        The Hub refused the token itself, e.g. revoked.
    """

    ALLOWED = "allowed"
    GATED = "gated"
    NOT_FOUND = "not_found"
    TOKEN_REJECTED = "token_rejected"
