from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import spool, store
from .exceptions import Conflict
from .serializers import LoginSerializer, ProjectSerializer


def user_payload(user):
    return {"username": user.get_username()} if user and user.is_authenticated else None


@method_decorator(ensure_csrf_cookie, name="dispatch")
class SessionView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"user": user_payload(request.user)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        credentials = LoginSerializer(data=request.data)
        if not credentials.is_valid():
            raise ValidationError("Enter a username and password.")
        user = authenticate(request, **credentials.validated_data)
        if user is None:
            raise ValidationError("Wrong username or password.")
        login(request, user)
        return Response({"user": user_payload(user)})


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response({"user": None})


class ProjectView(APIView):
    def get(self, request):
        return Response({"project": store.to_payload(store.project_for(request.user))})

    def put(self, request):
        data = ProjectSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            revision = store.save(store.project_for(request.user), data.validated_data)
        except store.StaleRevision as error:
            raise Conflict("Another tab saved this project. Copy any unsaved edits before reloading.") from error
        return Response({"revision": revision})


class CompileView(APIView):
    def post(self, request):
        data = ProjectSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(spool.compile_project(data.validated_data))


class ApiNotFound(APIView):
    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        raise NotFound("Not found.")


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "Reload the page and try again (security check failed)."}, status=403)
