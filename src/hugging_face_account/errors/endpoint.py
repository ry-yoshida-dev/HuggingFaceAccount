class UnsupportedEndpointError(ValueError):
    """
    A library call or a browser login cannot use the endpoint of the settings.

    ``transformers`` reads the endpoint only from ``HF_ENDPOINT`` when ``huggingface_hub`` is imported, so its
    ``from_pretrained`` cannot be pointed at another endpoint per call; neither can the browser login of
    ``huggingface_hub``.
    """
