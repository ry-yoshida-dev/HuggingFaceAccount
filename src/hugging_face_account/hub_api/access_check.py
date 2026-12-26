from dataclasses import dataclass

from .access_outcome import AccessOutcome


@dataclass(frozen=True)
class AccessCheck:
    """
    Answer of the Hub on whether a token may download a repository.

    Attributes
    ----------
    outcome : AccessOutcome
        What the Hub answered.
    server_message : str
        Message the Hub gave with a refusal, such as where a request for access stands; empty when none.
    """

    outcome: AccessOutcome
    server_message: str = ""
