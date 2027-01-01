import pytest

from hugging_face_account.repository_id_validator import RepositoryIdValidator


class TestRepositoryIdValidator:
    """Ids follow the rules of the Hub, so that no other path of its API can be reached with one."""

    @pytest.mark.parametrize("value", ["gpt2", "owner/model", "Owner-1/model_v1.5", "a/b", f"owner/{'a' * 96}"])
    def test_valid(self, value: str) -> None:
        RepositoryIdValidator.validate(value)

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "/",
            "owner/",
            "a/b/c",
            "owner/..",
            "owner/a..b",
            "owner/a--b",
            "-a/b",
            "a/b.",
            "a b/c",
            "owner/a?b=c",
            "a\n",
            "owner/a\u00e9b",
            "a\u65e5b/c",
            "owner/a\u0661b",
        ]
        + [f"owner/{'a' * 97}"],
    )
    def test_invalid(self, value: str) -> None:
        with pytest.raises(ValueError, match="repository id"):
            RepositoryIdValidator.validate(value)
