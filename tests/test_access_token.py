import pytest

from hugging_face_account import AccessToken, GivenCredential, HubSettings


class TestAccessToken:
    """A token never shows in repr or str, also inside settings, and pasted text is cleaned."""

    def test_token_is_masked(self) -> None:
        token: AccessToken = AccessToken("hf_secret")
        assert "hf_secret" not in repr(token)
        assert "hf_secret" not in str(token)
        assert "hf_secret" not in repr(HubSettings(credential=GivenCredential(token)))

    def test_pasted_token_is_stripped(self) -> None:
        assert AccessToken.parse("  hf_secret\n").secret == "hf_secret"

    @pytest.mark.parametrize("text", ["", "   ", "hf_a b"])
    def test_empty_or_spaced_token_is_refused(self, text: str) -> None:
        with pytest.raises(ValueError):
            _ = AccessToken.parse(text)

    def test_fingerprint_tells_tokens_apart_without_the_token(self) -> None:
        first: AccessToken = AccessToken("hf_first")
        assert first.fingerprint == AccessToken("hf_first").fingerprint != AccessToken("hf_second").fingerprint
        assert "hf_first" not in first.fingerprint

    def test_organization_tokens_are_told(self) -> None:
        assert AccessToken("api_org_x").is_organization_token
        assert not AccessToken("hf_x").is_organization_token
