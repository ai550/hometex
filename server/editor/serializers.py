from rest_framework import serializers

from common import validate_project

from . import store
from .names import clean_name


class ProjectSerializer(serializers.BaseSerializer):
    """Validation stays in common.validate_project, which the compiler worker also runs."""

    def to_internal_value(self, data):
        try:
            return validate_project(data)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from error

    def to_representation(self, instance):
        return store.to_payload(instance)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=False)
    password = serializers.CharField(max_length=4096, trim_whitespace=False)


class NameSerializer(serializers.Serializer):
    """The {name} body that creates or renames a workspace or project."""

    name = serializers.JSONField()

    def validate_name(self, value):
        try:
            return clean_name(value)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from error
