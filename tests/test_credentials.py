import pytest

from hugging_face_account import (
    AccessToken,
    AnonymousCredential,
    EnvironmentCredential,
    GivenCredential,
    StoredCredential,
    TokenStore,
)


class TestCredentials:
    """Each credential reads its own source only, and tells whether a login changes it."""

    @pytest.fixture
    def stored(self) -> AccessToken:
        token: AccessToken = AccessToken("hf_stored")
        TokenStore().save(token, "laptop")
        return token

    def test_stored_credential_ignores_the_environment(
        self, stored: AccessToken, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("HF_TOKEN", "hf_environment")
        assert StoredCredential().resolve(is_refreshed=False) == stored
        assert StoredCredential().is_login_effective

    def test_environment_credential_prefers_the_variable(
        self, stored: AccessToken, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        credential: EnvironmentCredential = EnvironmentCredential()
        assert credential.resolve(is_refreshed=False) == stored
        assert credential.is_login_effective
        monkeypatch.setenv("HUGGING_FACE_HUB_TOKEN", " hf_environment ")
        assert credential.resolve(is_refreshed=False) == AccessToken("hf_environment")
        assert not credential.is_login_effective

    def test_given_and_anonymous_credentials_ignore_the_login(self, stored: AccessToken) -> None:
        given: AccessToken = AccessToken("hf_given")
        assert GivenCredential(given).resolve(is_refreshed=False) == given
        assert AnonymousCredential().resolve(is_refreshed=False) is None
        assert stored != given
        assert not GivenCredential(given).is_login_effective
        assert not AnonymousCredential().is_login_effective

    def test_no_login_resolves_no_token(self) -> None:
        assert StoredCredential().resolve(is_refreshed=True) is None

    def test_environment_credential_needs_variable_names(self) -> None:
        with pytest.raises(ValueError):
            _ = EnvironmentCredential(variable_names=())
