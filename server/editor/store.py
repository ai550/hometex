"""Reads and writes workspaces and projects, and converts project contents to the JSON the client and compiler use."""

from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max
from django.db.models.functions import Lower
from django.utils import timezone

from .models import File, Folder, Project, Workspace
from .names import blank_project


class StaleRevision(Exception):
    pass


class DuplicateName(Exception):
    pass


def workspace_for(user, pk):
    """The user's workspace with this id, or None. Other accounts' workspaces are never found."""
    return Workspace.objects.filter(owner=user, pk=pk).first()


def project_for(user, pk):
    """The user's project with this id, or None. Other accounts' projects are never found."""
    return Project.objects.select_related("workspace").filter(workspace__owner=user, pk=pk).first()


def timestamp(value):
    return value.isoformat().replace("+00:00", "Z")


def workspace_summaries(user):
    # Django leaves out Meta.ordering in aggregate queries, so order by name here.
    workspaces = (
        Workspace.objects.filter(owner=user)
        .annotate(project_count=Count("projects"), project_updated_at=Max("projects__updated_at"))
        .order_by(Lower("name"), "pk")
    )
    return [
        {
            "id": workspace.pk,
            "name": workspace.name,
            "projectCount": workspace.project_count,
            "updatedAt": timestamp(max(filter(None, [workspace.updated_at, workspace.project_updated_at]))),
        }
        for workspace in workspaces
    ]


def workspace_summary(workspace):
    return {"id": workspace.pk, "name": workspace.name}


def project_summary(project):
    return {"id": project.pk, "name": project.name, "updatedAt": timestamp(project.updated_at)}


def workspace_detail(workspace):
    return {
        "workspace": workspace_summary(workspace),
        "projects": [project_summary(project) for project in workspace.projects.all()],
    }


def project_detail(project):
    return {
        "id": project.pk,
        "name": project.name,
        "workspace": workspace_summary(project.workspace),
        "content": to_payload(project),
    }


def saving_name(save):
    """Run save() in a savepoint, turning the case-insensitive unique name constraint into DuplicateName."""
    try:
        with transaction.atomic():
            return save()
    except IntegrityError as error:
        raise DuplicateName from error


def create_workspace(user, name):
    return saving_name(lambda: Workspace.objects.create(owner=user, name=name))


def rename(instance, name):
    instance.name = name

    def save():
        instance.save(update_fields=["name", "updated_at"])
        return instance

    return saving_name(save)


def create_project(workspace, name):
    """A new project holding the blank article, already saved at revision 1."""

    def create():
        project = Project.objects.create(workspace=workspace, name=name, revision=1)
        write_contents(project, blank_project(name))
        return project

    return saving_name(create)


def to_payload(project):
    files = list(project.files.select_related("folder"))
    if not files:
        return None
    return {
        "revision": project.revision,
        "files": [
            {
                "id": file.ident,
                "name": file.name,
                "source": file.source,
                **({"folderId": file.folder.ident} if file.folder else {}),
            }
            for file in files
        ],
        "folders": [{"id": f.ident, "name": f.name, "expanded": f.expanded} for f in project.folders.all()],
    }


def write_contents(project, data):
    project.files.all().delete()
    project.folders.all().delete()
    folders = Folder.objects.bulk_create(
        Folder(project=project, ident=f["id"], name=f["name"], expanded=f["expanded"], position=i)
        for i, f in enumerate(data["folders"])
    )
    by_ident = {folder.ident: folder for folder in folders}
    File.objects.bulk_create(
        File(
            project=project,
            ident=f["id"],
            name=f["name"],
            source=f["source"],
            folder=by_ident.get(f.get("folderId")),
            position=i,
        )
        for i, f in enumerate(data["files"])
    )


def save(project, data):
    """Save a validated project sent at data["revision"]. Returns the new revision."""
    with transaction.atomic():
        sent = data["revision"]
        updated = Project.objects.filter(pk=project.pk, revision=sent).update(
            revision=F("revision") + 1, updated_at=timezone.now()
        )
        if not updated:
            raise StaleRevision
        write_contents(project, data)
    return sent + 1


LEGACY_WORKSPACE = "My workspace"
LEGACY_PROJECT = "Imported project"


def legacy_import_project(owner):
    """The project an old server's project.json is imported into: "My workspace" / "Imported project"."""
    with transaction.atomic():
        workspace = Workspace.objects.filter(owner=owner, name__iexact=LEGACY_WORKSPACE).first()
        if workspace is None:
            workspace = Workspace.objects.create(owner=owner, name=LEGACY_WORKSPACE)
        project = workspace.projects.filter(name__iexact=LEGACY_PROJECT).first()
        if project is None:
            project = Project.objects.create(workspace=workspace, name=LEGACY_PROJECT)
        return project


def import_legacy(project, data):
    """Load a validated project.json from the stdlib server, keeping its revision."""
    with transaction.atomic():
        write_contents(project, data)
        Project.objects.filter(pk=project.pk).update(revision=data["revision"])
