import django.db.models.deletion
import django.db.models.functions.text
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

DEFAULT_WORKSPACE = "My workspace"
DEFAULT_PROJECT = "Main project"


def move_projects_into_workspaces(apps, schema_editor):
    """Each account's single project becomes "Main project" in a new workspace, "My workspace"."""
    Project = apps.get_model("editor", "Project")
    Workspace = apps.get_model("editor", "Workspace")
    for project in Project.objects.all():
        project.workspace = Workspace.objects.create(owner_id=project.owner_id, name=DEFAULT_WORKSPACE)
        project.name = DEFAULT_PROJECT
        project.save(update_fields=["workspace", "name"])


class Migration(migrations.Migration):
    dependencies = [
        ("editor", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Workspace",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "owner",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="workspaces",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": [django.db.models.functions.text.Lower("name"), "pk"]},
        ),
        migrations.AddField(
            model_name="project",
            name="workspace",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="projects",
                to="editor.workspace",
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="name",
            field=models.CharField(default=DEFAULT_PROJECT, max_length=80),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="project",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.RunPython(move_projects_into_workspaces, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="project",
            name="workspace",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="projects",
                to="editor.workspace",
            ),
        ),
        migrations.RemoveField(model_name="project", name="owner"),
        migrations.AlterModelOptions(
            name="project",
            options={"ordering": [django.db.models.functions.text.Lower("name"), "pk"]},
        ),
        migrations.AddConstraint(
            model_name="workspace",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("name"), models.F("owner"), name="unique_workspace_name"
            ),
        ),
        migrations.AddConstraint(
            model_name="project",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("name"), models.F("workspace"), name="unique_project_name"
            ),
        ),
    ]
