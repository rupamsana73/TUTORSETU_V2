from pathlib import PurePosixPath
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import Storage, default_storage
from django.http import Http404, HttpResponse
from django.urls import reverse
from django.utils.deconstruct import deconstructible

from core.models import StoredUpload


@deconstructible
class DatabaseStorage(Storage):
    prefix = "images/"
    name_prefix = ""

    def _key(self, name):
        return self.prefix + name

    def _save(self, name, content):
        name = self.name_prefix + uuid4().hex + PurePosixPath(name).suffix.lower()
        StoredUpload.objects.create(key=self._key(name), data=content.read())
        return name

    def _open(self, name, mode="rb"):
        try:
            row = StoredUpload.objects.get(pk=self._key(name))
        except StoredUpload.DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(bytes(row.data), name=name)

    def exists(self, name):
        return StoredUpload.objects.filter(pk=self._key(name)).exists()

    def delete(self, name):
        StoredUpload.objects.filter(pk=self._key(name)).delete()

    def size(self, name):
        return self._open(name).size

    def url(self, name):
        return reverse("stored_image", args=[name])


def stored_image(request, name):
    types = {".jpeg": "image/jpeg", ".jpg": "image/jpeg", ".png": "image/png",
             ".webp": "image/webp", ".gif": "image/gif"}
    mime = types.get(PurePosixPath(name).suffix)
    if not mime:
        raise Http404
    try:
        image = default_storage.open(name)
    except FileNotFoundError as exc:
        raise Http404 from exc
    return HttpResponse(image.read(), content_type=mime)
