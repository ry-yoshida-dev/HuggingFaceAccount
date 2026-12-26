from enum import Enum


class AccessStatus(Enum):
    """
    Whether the files of a Hugging Face Hub repository can be downloaded with the token of some settings.

    Attributes
    ----------
    GRANTED : str
        The files can be downloaded, with the token or without one.
    LOGIN_NEEDED : str
        The repository is shared on request, and no token is used or the Hub refuses the token.
    APPROVAL_NEEDED : str
        The repository is shared on request, and its owner has not approved the account of the token.
    NOT_FOUND : str
        The repository does not exist, or it is private and the account of the token, if any, cannot see it.
    UNKNOWN : str
        The Hub was not asked, as the settings are offline or it was unreachable a moment ago, or it answered
        otherwise than expected; loading the files tells.
    """

    GRANTED = "granted"
    LOGIN_NEEDED = "login_needed"
    APPROVAL_NEEDED = "approval_needed"
    NOT_FOUND = "not_found"
    UNKNOWN = "unknown"

    @property
    def is_refused(self) -> bool:
        """
        Whether the Hub answered that the files cannot be downloaded now.

        Returns
        -------
        bool
            True until the user logs in, the owner approves the account, or the repository becomes visible.
        """
        match self:
            case AccessStatus.LOGIN_NEEDED | AccessStatus.APPROVAL_NEEDED | AccessStatus.NOT_FOUND:
                return True
            case AccessStatus.GRANTED | AccessStatus.UNKNOWN:
                return False
