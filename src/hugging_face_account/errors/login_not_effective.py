class LoginNotEffectiveError(PermissionError):
    """
    Logging in or out would not change the token the settings use.

    The stored login is used only by ``StoredCredential``, and by ``EnvironmentCredential`` while its environment
    variables are unset.
    """
