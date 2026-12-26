from enum import Enum


class DevicePollStatus(Enum):
    """
    Answer of one poll of the token of a browser login (RFC 8628).

    Attributes
    ----------
    GRANTED : str
        The user approved the code and the Hub issued a token.
    PENDING : str
        The user has not approved the code yet.
    SLOW_DOWN : str
        The Hub asks to poll less often.
    TRANSIENT : str
        No conclusive answer, such as a network failure or a server error; polling goes on.
    EXPIRED : str
        The code expired.
    DENIED : str
        The user denied the request.
    FAILED : str
        Another OAuth error, which ends the login.
    """

    GRANTED = "granted"
    PENDING = "pending"
    SLOW_DOWN = "slow_down"
    TRANSIENT = "transient"
    EXPIRED = "expired"
    DENIED = "denied"
    FAILED = "failed"
