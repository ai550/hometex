import json

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser

from common import MAX_REQUEST

from .exceptions import RequestTooLarge


class ProjectJSONParser(JSONParser):
    """JSON only, read up to the 256 KiB project limit."""

    def parse(self, stream, media_type=None, parser_context=None):
        length = parser_context["request"].META.get("CONTENT_LENGTH", "")
        if length.isdecimal() and int(length) > MAX_REQUEST:
            raise RequestTooLarge
        raw = stream.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise RequestTooLarge
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError) as error:
            raise ParseError("Invalid JSON request.") from error
