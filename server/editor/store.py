"""Converts between the database rows and the project JSON the client and compiler use."""

from django.db import transaction
from django.db.models import F

from .models import File, Folder, Project


class StaleRevision(Exception):
    pass


def project_for(user):
    project, _ = Project.objects.get_or_create(owner=user)
    return project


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
        if not Project.objects.filter(pk=project.pk, revision=sent).update(revision=F("revision") + 1):
            raise StaleRevision
        write_contents(project, data)
    return sent + 1


def import_legacy(project, data):
    """Load a validated project.json from the stdlib server, keeping its revision."""
    with transaction.atomic():
        write_contents(project, data)
        Project.objects.filter(pk=project.pk).update(revision=data["revision"])
