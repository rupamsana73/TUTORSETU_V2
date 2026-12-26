"""Store new files in private Supabase Storage. Existing rows remain readable."""
from pathlib import PurePosixPath
from uuid import uuid4

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils.deconstruct import deconstructible

from .db_storage import DatabaseStorage


class StorageUnavailable(OSError):
    pass


@deconstructible
class ObjectStorage(DatabaseStorage):
    def _remote(self, method, name, data=None):
        key = self.prefix + name.removeprefix(self.name_prefix + "vault-")
        try:
            response = requests.request(
                method, settings.TUTOR_FILES_URL, params={"key": key},
                headers={"x-tutor-key": settings.TUTOR_FILES_KEY}, data=data,
                timeout=(12, 20), allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise StorageUnavailable("Upload service unavailable") from exc
        if response.status_code == 404 and method == "GET":
            raise FileNotFoundError(name)
        if response.status_code not in (200, 201, 204):
            raise StorageUnavailable("Upload service unavailable")
        return response.content

    def _save(self, name, content):
        suffix = PurePosixPath(name).suffix.lower()
        name = self.name_prefix + "vault-" + uuid4().hex + suffix
        self._remote("PUT", name, content.read())
        return name

    def _open(self, name, mode="rb"):
        if not name.startswith(self.name_prefix + "vault-"):
            return super()._open(name, mode)
        return ContentFile(self._remote("GET", name), name=name)

    def exists(self, name):
        if not name.startswith(self.name_prefix + "vault-"):
            return super().exists(name)
        try:
            self._open(name)
            return True
        except FileNotFoundError:
            return False

    def delete(self, name):
        if name.startswith(self.name_prefix + "vault-"):
            self._remote("DELETE", name)
        else:
            super().delete(name)
