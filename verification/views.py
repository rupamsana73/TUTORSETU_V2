"""Tutor-side verification submission (admin queue lives in core.manage)."""
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from tutors.models import TutorProfile
from django.shortcuts import redirect, render
from django_ratelimit.decorators import ratelimit

from accounts.decorators import tutor_required
from core.ratelimits import RATE_LIMITS
from core.utils import audit
from tutors.models import VerificationStatus

from .forms import VerificationUploadForm
from .models import DocumentType, TutorVerification, VerificationDocument


@tutor_required
def verification_status_view(request):
    tutor = request.user.tutor_profile
    latest = tutor.verifications.first()
    return render(
        request, "verification/status.html",
        {"tutor": tutor, "latest": latest,
         "documents": latest.documents.all() if latest else []},
    )


@ratelimit(key="user", rate=RATE_LIMITS["upload"], method="POST", block=True)
@tutor_required
def submit_verification(request):
    tutor = request.user.tutor_profile
    if tutor.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.SUSPENDED) or tutor.is_deleted:
        messages.info(request, "This profile cannot submit another application.")
        return redirect("verification:status")
    if request.method == "POST":
        form = VerificationUploadForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                tutor = TutorProfile.objects.select_for_update().get(pk=tutor.pk)
                latest = tutor.verifications.first()
                if (tutor.is_deleted or tutor.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.SUSPENDED)
                        or (latest and latest.status == VerificationStatus.PENDING and not latest.reviewed_at)):
                    messages.info(request, "Check your current verification status before submitting again.")
                    return redirect("verification:status")
                verification = TutorVerification.objects.create(tutor=tutor, files_checked_at=timezone.now())
                mapping = (
                    (DocumentType.ID_DOCUMENT, "id_document"),
                    (DocumentType.QUALIFICATION, "qualification_certificate"),
                    (DocumentType.EXPERIENCE, "experience_certificate"),
                    (DocumentType.PHOTO, "profile_photo"),
                )
                for doc_type, field in mapping:
                    upload = form.cleaned_data.get(field)
                    if upload:
                        VerificationDocument.objects.create(
                            verification=verification, document_type=doc_type, file=upload
                        )
                tutor.verification_status = VerificationStatus.PENDING
                tutor.save(update_fields=["verification_status", "updated_at"])
            audit(request, "VERIFICATION_SUBMITTED", target=f"verification:{verification.pk}")
            messages.success(request, "File checks passed. Your credentials are queued for review.")
            return redirect("verification:status")
    else:
        form = VerificationUploadForm()
    return render(request, "verification/submit.html", {"form": form})
