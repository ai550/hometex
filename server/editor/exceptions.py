from django.core.exceptions import RequestDataTooBig
from rest_framework import exceptions, status


class RequestTooLarge(exceptions.APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "The project exceeds the 256 KiB text limit."


class Conflict(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT


class ServiceError(exceptions.APIException):
    def __init__(self, detail, status_code):
        super().__init__(detail)
        self.status_code = status_code


MESSAGES = {
    exceptions.NotAuthenticated: "Sign in to continue.",
    exceptions.AuthenticationFailed: "Sign in to continue.",
    exceptions.UnsupportedMediaType: "Send a same-origin JSON request.",
}


def first_message(data):
    if isinstance(data, dict):
        data = data.get("detail", next(iter(data.values()), ""))
    if isinstance(data, list):
        data = data[0] if data else ""
    return str(data)


def handler(exc, context):
    """Every API error is {"error": "..."}, as the client expects."""
    # Imported here: rest_framework.views loads the parser, which imports this module.
    from rest_framework.views import exception_handler

    if isinstance(exc, RequestDataTooBig):
        exc = RequestTooLarge()
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, exceptions.Throttled):
        message = f"Too many sign-in attempts. Try again in {int(exc.wait or 60)} seconds."
    else:
        message = next((text for kind, text in MESSAGES.items() if isinstance(exc, kind)), None)
    response.data = {"error": message or first_message(response.data)}
    return response
