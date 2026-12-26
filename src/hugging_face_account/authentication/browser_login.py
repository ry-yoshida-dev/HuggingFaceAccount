from dataclasses import dataclass, field
from threading import Event


@dataclass(frozen=True, kw_only=True)
class BrowserLogin:
    """
    A browser login waiting for the user to approve its code on the Hugging Face website.

    Show ``verification_url`` (or the page and ``user_code``) to the user, then pass this object to
    ``HubAccount.finish_browser_login``. ``cancel`` may be called from any thread.

    Attributes
    ----------
    user_code : str
        Code the website shows, so the user can tell the request is theirs.
    verification_url : str
        Page approving the code, with the code filled in when the Hub supports it.
    device_code : str
        Code the token is polled with; kept out of ``repr`` as it yields the token once approved.
    interval_seconds : float
        Wait between polls the Hub asks for.
    deadline : float
        Time on the clock of the account at which the code expires.

    Raises
    ------
    ValueError
        If a code or the URL is empty, or ``interval_seconds`` is negative.
    """

    user_code: str
    verification_url: str
    device_code: str = field(repr=False)
    interval_seconds: float
    deadline: float
    _cancellation: Event = field(default_factory=Event, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.user_code or not self.verification_url or not self.device_code:
            raise ValueError("user_code, verification_url, and device_code must not be empty.")
        if self.interval_seconds < 0:
            raise ValueError(f"interval_seconds must not be negative. got {self.interval_seconds}")

    @property
    def is_cancelled(self) -> bool:
        """
        Whether ``cancel`` was called.

        Returns
        -------
        bool
            True once cancelled.
        """
        return self._cancellation.is_set()

    def cancel(self) -> None:
        """Stop waiting for the approval; a wait in progress ends at once."""
        self._cancellation.set()

    def wait(self, seconds: float) -> bool:
        """
        Sleep between polls, waking up early when cancelled.

        Parameters
        ----------
        seconds : float
            Time to sleep.

        Returns
        -------
        bool
            True when cancelled.
        """
        return self._cancellation.wait(max(seconds, 0.0))
