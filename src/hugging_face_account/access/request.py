from enum import Enum


class AccessRequest(Enum):
    """
    Where the request of an account for a repository shared on request stands, as the Hub tells it.

    The Hub tells it only in the wording of its refusal, so a wording not recognized is ``UNCLEAR``.

    Attributes
    ----------
    NOT_SENT : str
        The account has not asked for access yet.
    PENDING : str
        The account asked, and the owner has not reviewed the request yet.
    DECLINED : str
        The owner declined the request.
    UNCLEAR : str
        The Hub did not tell: no token is used, the account may already download, the settings are offline, the Hub
        is unreachable, or its wording is not recognized.
    """

    NOT_SENT = "not_sent"
    PENDING = "pending"
    DECLINED = "declined"
    UNCLEAR = "unclear"
