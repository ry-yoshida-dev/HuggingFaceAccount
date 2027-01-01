import pytest

from hugging_face_account import AccessStatus, AccountIdentity, RepositoryAccessError


class TestRepositoryAccessError:
    """The error says what the repository needs, and is raised for refusals only."""

    @pytest.mark.parametrize(
        ("status", "reason"),
        [
            (AccessStatus.LOGIN_NEEDED, "login"),
            (AccessStatus.APPROVAL_NEEDED, "approval"),
            (AccessStatus.NOT_FOUND, "not exist"),
        ],
    )
    def test_refusals(self, status: AccessStatus, reason: str) -> None:
        error: RepositoryAccessError = RepositoryAccessError("owner/model", status)
        assert (error.repository_id, error.status) == ("owner/model", status)
        assert str(error).startswith("owner/model") and reason in str(error)

    @pytest.mark.parametrize("status", [AccessStatus.GRANTED, AccessStatus.UNKNOWN])
    def test_other_states_are_no_refusal(self, status: AccessStatus) -> None:
        assert not status.is_refused
        with pytest.raises(ValueError, match="refusal"):
            _ = RepositoryAccessError("owner/model", status)


class TestAccountIdentity:
    """A login is stored under the name of its token, and that of a browser login, which has none, under the account."""

    def test_stored_token_name(self) -> None:
        assert AccountIdentity(name="someone", token_name="laptop").stored_token_name == "laptop"
        assert AccountIdentity(name="someone").stored_token_name == "oauth-someone"

    def test_empty_name(self) -> None:
        with pytest.raises(ValueError, match="name"):
            _ = AccountIdentity(name="")
