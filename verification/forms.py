"""Verification submission forms."""
from hashlib import sha256
from pathlib import Path
from django import forms

from core.validators import validate_document, validate_image


def check_document(upload):
    """Check the actual format. Never infer identity from a readable file."""
    validate_document(upload)
    try:
        suffix = Path(upload.name).suffix.lower()
        if suffix == ".pdf":
            from pypdf import PdfReader
            if upload.read(5) != b"%PDF-":
                raise ValueError
            upload.seek(0)
            pdf = PdfReader(upload, strict=True)
            if pdf.is_encrypted or not pdf.pages:
                raise ValueError
        else:
            from PIL import Image
            image = Image.open(upload)
            if image.format != ("PNG" if suffix == ".png" else "JPEG"):
                raise ValueError
            image.verify()
    except Exception as exc:
        raise forms.ValidationError("Choose a readable JPG, PNG or unlocked PDF matching its extension.") from exc
    finally:
        upload.seek(0)



class VerificationUploadForm(forms.Form):
    id_document = forms.FileField(validators=[check_document], label="ID document")
    qualification_certificate = forms.FileField(
        validators=[check_document], label="Qualification certificate"
    )
    experience_certificate = forms.FileField(
        validators=[check_document], required=False, label="Experience certificate (optional)"
    )
    profile_photo = forms.FileField(
        validators=[validate_image], required=False, label="Profile photo (optional)"
    )

    def clean(self):
        data = super().clean()
        seen = set()
        for field in self.fields:
            upload = data.get(field)
            if not upload:
                continue
            fingerprint = sha256()
            for block in upload.chunks():
                fingerprint.update(block)
            upload.seek(0)
            digest = fingerprint.digest()
            if digest in seen:
                self.add_error(field, "This file was already selected. Choose a different document.")
            seen.add(digest)
        return data
