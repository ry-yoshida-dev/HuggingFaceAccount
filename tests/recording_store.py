from dataclasses import dataclass, field
from typing import override

from hugging_face_account import AccessToken, TokenStore


@dataclass(frozen=True)
class RecordingStore(TokenStore):
    """Stored login with nobody logged in, recording whether each read may renew the token."""

    reads: list[bool] = field(default_factory=list[bool])

    @override
    def read(self, *, is_refreshed: bool) -> AccessToken | None:
        self.reads.append(is_refreshed)
        return None
