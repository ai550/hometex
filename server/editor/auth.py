from rest_framework import authentication


class SessionAuthentication(authentication.SessionAuthentication):
    """Session auth that answers 401 (not 403) when nobody is signed in, so the client knows to show the login."""

    def authenticate_header(self, request):
        return "Session"
