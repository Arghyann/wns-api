from rest_framework.views import exception_handler as drf_handler


def exception_handler(exc, context):
    """Uniform shape: {"detail": str, "errors": {field: [msgs]}?}."""
    response = drf_handler(exc, context)
    if response is not None and isinstance(response.data, dict) and "detail" not in response.data:
        errors = response.data
        response.data = {"detail": "Validation failed.", "errors": errors}
    return response
