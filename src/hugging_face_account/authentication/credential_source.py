from enum import Enum


class CredentialSource(Enum):
    """
    Where the token comes from, as written in a configuration file.

    A configuration names only a source, never a token, so that secrets stay out of files; a token the program holds
    is passed in code as a ``GivenCredential``.

    Attributes
    ----------
    ENVIRONMENT
        An environment variable, else the stored login, as ``EnvironmentCredential`` reads them.
    STORED
        The stored login of ``hf auth login``, as ``StoredCredential`` reads it.
    ANONYMOUS
        No token, as ``AnonymousCredential``.
    """

    ENVIRONMENT = "environment"
    STORED = "stored"
    ANONYMOUS = "anonymous"
