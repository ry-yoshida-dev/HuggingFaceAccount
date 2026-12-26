import pytest

from hugging_face_account import AccessToken, CredentialSource, HubSettings, TokenStore

VARIABLES: tuple[str, ...] = HubSettings.DEFAULT_TOKEN_VARIABLE_NAMES


class TestCredentialSource:
    """Each source reads its own place only, and tells whether a login changes its token."""

    @pytest.fixture
    def stored(self) -> AccessToken:
        token: AccessToken = AccessToken("hf_stored")
        TokenStore().save(token, "laptop")
        return token

    def test_stored_source_ignores_the_environment(self, stored: AccessToken, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HF_TOKEN", "hf_environment")
        assert CredentialSource.STORED.resolve(VARIABLES, TokenStore(), is_refreshed=False) == stored
        assert CredentialSource.STORED.is_login_effective(VARIABLES)

    def test_environment_source_prefers_the_variable(
        self, stored: AccessToken, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source: CredentialSource = CredentialSource.ENVIRONMENT
        assert source.resolve(VARIABLES, TokenStore(), is_refreshed=False) == stored
        assert source.is_login_effective(VARIABLES)
        monkeypatch.setenv("HUGGING_FACE_HUB_TOKEN", " hf_environment ")
        assert source.resolve(VARIABLES, TokenStore(), is_refreshed=False) == AccessToken("hf_environment")
        assert not source.is_login_effective(VARIABLES)

    def test_anonymous_source_and_given_tokens_ignore_the_login(self, stored: AccessToken) -> None:
        given: AccessToken = AccessToken("hf_given")
        assert CredentialSource.ANONYMOUS.resolve(VARIABLES, TokenStore(), is_refreshed=False) is None
        assert not CredentialSource.ANONYMOUS.is_login_effective(VARIABLES)
        settings: HubSettings = HubSettings(credential=CredentialSource.STORED).with_token(given)
        assert settings.token() == given != stored
        assert not settings.is_login_effective

    def test_no_login_resolves_no_token(self) -> None:
        assert CredentialSource.STORED.resolve(VARIABLES, TokenStore(), is_refreshed=True) is None
