from dataclasses import dataclass

from ..authentication import TokenGrant
from .device_poll_status import DevicePollStatus


@dataclass(frozen=True)
class DevicePoll:
    """
    Result of one poll of the token of a browser login.

    Attributes
    ----------
    status : DevicePollStatus
        What the Hub answered.
    grant : TokenGrant | None
        The issued token, present exactly when ``status`` is ``GRANTED``.
    message : str
        Description of an error the Hub gave; empty when none.

    Raises
    ------
    ValueError
        If ``grant`` is given without ``GRANTED`` or missing with it.
    """

    status: DevicePollStatus
    grant: TokenGrant | None = None
    message: str = ""

    def __post_init__(self) -> None:
        if (self.status is DevicePollStatus.GRANTED) != (self.grant is not None):
            raise ValueError("grant must be given exactly when the status is GRANTED.")
