class LoginNotEffectiveError(PermissionError):
    """
    Logging in or out would not change the token the settings use.

    The stored login is used only by ``CredentialSource.STORED``, and by ``CredentialSource.ENVIRONMENT`` while its
    environment variables are unset, never with a token given by ``HubSettings.with_token``.
    """
