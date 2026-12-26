from unittest.mock import patch, Mock

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from .models import StoredUpload
from .object_storage import ObjectStorage, StorageUnavailable


@override_settings(TUTOR_FILES_URL="https://example.supabase.co/functions/v1/tutor-files",
                   TUTOR_FILES_KEY="local-only")
class FileTests(TestCase):
    @patch("core.object_storage.requests.request")
    def test_private_objects_and_legacy_reads(self, send):
        store = ObjectStorage()
        store.prefix = "verification/"
        store.name_prefix = "private/verification/"
        send.return_value = Mock(status_code=201, content=b"")
        name = store.save("certificate.pdf", ContentFile(b"document"))
        self.assertTrue(name.startswith("private/verification/vault-"))
        self.assertNotIn("certificate", name)
        self.assertFalse(StoredUpload.objects.exists())
        self.assertTrue(send.call_args.kwargs["params"]["key"].startswith("verification/"))
        send.return_value = Mock(status_code=200, content=b"document")
        self.assertEqual(store.open(name).read(), b"document")
        store.delete(name)
        self.assertEqual(send.call_args.args[0], "DELETE")
        StoredUpload.objects.create(key="verification/legacy.pdf", data=b"legacy")
        self.assertEqual(store.open("legacy.pdf").read(), b"legacy")

    @patch("core.object_storage.requests.request")
    def test_failure_cannot_silently_fill_database(self, send):
        send.return_value = Mock(status_code=503, content=b"")
        with self.assertRaises(StorageUnavailable):
            ObjectStorage().save("picture.png", ContentFile(b"file"))
        self.assertFalse(StoredUpload.objects.exists())
