import logging

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import Http404, HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import spool, store
from .exceptions import Conflict
from .serializers import LoginSerializer, NameSerializer, ProjectSerializer

account_logger = logging.getLogger("hometex.account")


def log_failed_sign_in(username):
    """Names only accounts that exist: people sometimes type their password into the username field."""
    if get_user_model().objects.filter(username=username).exists():
        account_logger.warning("Failed sign-in for %s", username)
    else:
        account_logger.warning("Failed sign-in for an unknown account")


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
            log_failed_sign_in(credentials.validated_data["username"])
            raise ValidationError("Wrong username or password.")
        login(request, user)
        account_logger.info("%s signed in", user.get_username())
        return Response({"user": user_payload(user)})


class LogoutView(APIView):
    def post(self, request):
        username = request.user.get_username()
        logout(request)
        account_logger.info("%s signed out", username)
        return Response({"user": None})


def read_name(request):
    data = NameSerializer(data=request.data)
    if not data.is_valid():
        errors = data.errors.get("name") or ["Enter a name."]
        raise ValidationError(str(errors[0]))
    return data.validated_data["name"]


def named(save, kind, name):
    try:
        return save()
    except store.DuplicateName as error:
        raise ValidationError(f"A {kind} named \u201c{name}\u201d already exists.") from error


def get_workspace(request, pk):
    if (workspace := store.workspace_for(request.user, pk)) is None:
        raise NotFound("This workspace no longer exists.")
    return workspace


def get_project(request, pk):
    if (project := store.project_for(request.user, pk)) is None:
        raise NotFound("This project no longer exists.")
    return project


class WorkspaceListView(APIView):
    def get(self, request):
        return Response({"workspaces": store.workspace_summaries(request.user)})

    def post(self, request):
        name = read_name(request)
        workspace = named(lambda: store.create_workspace(request.user, name), "workspace", name)
        return Response(store.workspace_summary(workspace), status=status.HTTP_201_CREATED)


class WorkspaceView(APIView):
    def get(self, request, pk):
        return Response(store.workspace_detail(get_workspace(request, pk)))

    def patch(self, request, pk):
        workspace = get_workspace(request, pk)
        name = read_name(request)
        return Response(store.workspace_summary(named(lambda: store.rename(workspace, name), "workspace", name)))

    def delete(self, request, pk):
        get_workspace(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceProjectsView(APIView):
    def post(self, request, pk):
        workspace = get_workspace(request, pk)
        name = read_name(request)
        project = named(lambda: store.create_project(workspace, name), "project", name)
        return Response(store.project_summary(project), status=status.HTTP_201_CREATED)


class ProjectView(APIView):
    def get(self, request, pk):
        return Response({"project": store.project_detail(get_project(request, pk))})

    def patch(self, request, pk):
        project = get_project(request, pk)
        name = read_name(request)
        return Response(store.project_summary(named(lambda: store.rename(project, name), "project", name)))

    def delete(self, request, pk):
        get_project(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectContentView(APIView):
    def put(self, request, pk):
        project = get_project(request, pk)
        data = ProjectSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            revision = store.save(project, data.validated_data)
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


def single_page_app(request):
    """The client's index.html for its own routes, such as /workspaces/3, so a reload finds the page."""
    index = settings.STATIC / "index.html"
    if not index.is_file():
        raise Http404
    return HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "Reload the page and try again (security check failed)."}, status=403)
