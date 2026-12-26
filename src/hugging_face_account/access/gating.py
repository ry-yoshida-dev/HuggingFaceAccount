from enum import Enum


class Gating(Enum):
    """
    How a repository shares its files, as its information on the Hub tells.

    Attributes
    ----------
    NOT_GATED : str
        Anyone who can see the repository may download its files.
    AUTOMATIC : str
        Shared on request, and the Hub approves each request at once.
    MANUAL : str
        Shared on request, and the owner approves each request by hand.
    UNKNOWN : str
        The Hub was not asked or did not tell, e.g. offline.
    """

    NOT_GATED = "not_gated"
    AUTOMATIC = "automatic"
    MANUAL = "manual"
    UNKNOWN = "unknown"

    @classmethod
    def from_hub(cls, gated: object) -> "Gating":
        """
        Read the ``gated`` field of the repository information of the Hub.

        Parameters
        ----------
        gated : object
            ``False``, ``"auto"``, or ``"manual"`` as the Hub answers it.

        Returns
        -------
        Gating
            ``UNKNOWN`` for any other value.
        """
        match gated:
            case False:
                return cls.NOT_GATED
            case "auto":
                return cls.AUTOMATIC
            case "manual":
                return cls.MANUAL
            case _:
                return cls.UNKNOWN
