from ..access import AccessStatus


class RepositoryAccessError(PermissionError):
    """
    The files of a repository cannot be downloaded before the user logs in or its owner approves the account.

    Attributes
    ----------
    repository_id : str
        ``<owner>/<name>`` of the repository.
    status : AccessStatus
        ``LOGIN_NEEDED``, ``APPROVAL_NEEDED``, or ``NOT_FOUND``.
    """

    def __init__(self, repository_id: str, status: AccessStatus) -> None:
        """
        Build the error of one repository.

        Parameters
        ----------
        repository_id : str
            ``<owner>/<name>`` of the repository.
        status : AccessStatus
            What the Hub answered.

        Raises
        ------
        ValueError
            If ``status`` is not a refusal.
        """
        if not status.is_refused:
            raise ValueError(f"status must be a refusal. got {status}")
        match status:
            case AccessStatus.LOGIN_NEEDED:
                reason: str = "needs a Hugging Face login"
            case AccessStatus.APPROVAL_NEEDED:
                reason = "needs the approval of its owner for the logged-in account"
            case _:
                reason = "does not exist or is not visible to the account"
        super().__init__(f"{repository_id} {reason}.")
        self.repository_id: str = repository_id
        self.status: AccessStatus = status
