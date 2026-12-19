import logging
import time

from django.utils.encoding import escape_uri_path

request_logger = logging.getLogger("hometex.request")


def log_requests(get_response):
    """One line per request. The query string, headers and body are left out: they can hold private data."""

    def middleware(request):
        started = time.monotonic()
        response = get_response(request)
        # Escaped, so a path cannot hold a line break that fakes another log line.
        path = escape_uri_path(request.path)
        duration = (time.monotonic() - started) * 1000
        request_logger.info("%s %s %s %.0fms", request.method, path, response.status_code, duration)
        return response

    return middleware


def no_store(get_response):
    """Nothing HomeTeX serves should be cached: the API holds private documents."""

    def middleware(request):
        response = get_response(request)
        response["Cache-Control"] = "no-store"
        return response

    return middleware
