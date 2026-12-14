import json
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from common import MAX_REQUEST, validate_project
from editor import store

FIRST_USER = "hometex"


class Command(BaseCommand):
    help = "Create the first account from HOMETEX_PASSWORD and import a project.json left by the old server."

    def handle(self, *args, **options):
        users = get_user_model()
        if not users.objects.exists():
            password = os.environ.get("HOMETEX_PASSWORD", "")
            if len(password) < 20:
                raise CommandError("Set HOMETEX_PASSWORD to at least 20 characters to create the first account.")
            users.objects.create_superuser(FIRST_USER, password=password)
            self.stdout.write(f"Created the account '{FIRST_USER}'.")
        self.import_legacy_project(users)

    def import_legacy_project(self, users):
        legacy = settings.DATA / "project.json"
        if not legacy.is_file():
            return
        owner = (
            users.objects.filter(username=FIRST_USER).first()
            or users.objects.filter(is_superuser=True).order_by("pk").first()
        )
        if owner is None:
            raise CommandError(f"Found {legacy} but no account to import it into.")
        project = store.legacy_import_project(owner)
        if project.files.exists():
            self.stderr.write(f"{legacy} was not imported: '{owner}' already has the project it would go into.")
            return
        raw = legacy.read_bytes()
        if len(raw) > MAX_REQUEST:
            raise CommandError(f"{legacy} exceeds the project size limit.")
        try:
            data = validate_project(json.loads(raw))
        except (ValueError, UnicodeError) as error:
            raise CommandError(f"{legacy} is not a valid project: {error}") from error
        store.import_legacy(project, data)
        legacy.rename(legacy.with_name("project.json.imported"))
        self.stdout.write(f"Imported {legacy} into '{project.workspace.name}' / '{project.name}' for '{owner}'.")
