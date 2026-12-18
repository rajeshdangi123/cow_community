from django.contrib import admin
from django.utils.html import format_html, format_html_join
from django.urls import reverse

from .moderation import classify_image
from .models import Donation, DonationPhoto, DonorProfile


class DonationPhotoInline(admin.TabularInline):
    model = DonationPhoto
    extra = 0
    fields = ("image_preview", "moderation_status", "moderation_score", "uploaded_at")
    readonly_fields = ("image_preview", "moderation_status", "moderation_score", "uploaded_at")
    can_delete = False

    @admin.display(description="Submitted photo")
    def image_preview(self, obj):
        if not obj.pk:
            return ""
        photo_url = reverse("donation_gallery_photo", args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" alt="Submitted donation photo" style="height:120px;max-width:180px;object-fit:cover"></a>', photo_url, photo_url)


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = ("donor", "amount", "payment_reference", "photo_previews", "is_approved", "created_at")
    list_filter = ("is_approved", "created_at")
    search_fields = ("donor__username", "message", "payment_reference")
    inlines = (DonationPhotoInline,)
    readonly_fields = ("created_at", "donor_registration_details", "payment_reference")
    fieldsets = (
        ("Donation details", {"fields": ("donor", "donor_registration_details", "amount", "payment_reference", "message", "created_at")}),
        ("Review", {"fields": ("is_approved",)}),
    )

    @admin.action(description="Verify selected donations (superuser only)")
    def verify_selected_donations(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only a superuser can verify donations.", level="error")
            return
        changed = queryset.update(is_approved=True)
        self.message_user(request, f"{changed} donation(s) verified.")

    actions = ("verify_selected_donations", "reject_donations")

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            fields.append("is_approved")
        return fields

    @admin.display(description="Submitted photos")
    def photo_previews(self, obj):
        photos = list(obj.photos.all())
        if not photos and not obj.photo:
            return "No photo"
        previews = []
        if obj.photo:
            photo_url = reverse("donation_photo", args=[obj.pk])
            previews.append(format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" alt="Submitted donation photo" style="height:80px;max-width:120px;object-fit:cover"></a>', photo_url, photo_url))
        for photo in photos:
            photo_url = reverse("donation_gallery_photo", args=[photo.pk])
            previews.append(format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" alt="Submitted donation photo" style="height:80px;max-width:120px;object-fit:cover"></a>', photo_url, photo_url))
        return format_html_join(" ", "{}", ((preview,) for preview in previews))

    @admin.display(description="Donor registration details")
    def donor_registration_details(self, obj):
        profile = getattr(obj.donor, "donor_profile", None)
        if not profile:
            return "No registration profile"
        photo = "No donor photo"
        if profile.photo:
            url = profile.photo.url
            photo = format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" alt="Donor photo" style="height:80px;width:80px;border-radius:50%;object-fit:cover"></a>', url, url)
        return format_html("{} · {} · {}", profile.full_name, profile.mobile_number, photo)

    @admin.action(description="Hide selected donations from public display")
    def reject_donations(self, request, queryset):
        queryset.update(is_approved=False)


@admin.register(DonationPhoto)
class DonationPhotoAdmin(admin.ModelAdmin):
    list_display = ("donation", "moderation_status", "moderation_score", "uploaded_at")
    list_filter = ("moderation_status",)
    list_select_related = ("donation",)
    actions = ("mark_safe", "mark_rejected", "rerun_ai_check")

    @admin.action(description="Mark selected photos as SAFE (superuser only)")
    def mark_safe(self, request, queryset):
        if request.user.is_superuser:
            queryset.update(moderation_status=DonationPhoto.SAFE)

    @admin.action(description="Mark selected photos as REJECTED (superuser only)")
    def mark_rejected(self, request, queryset):
        if request.user.is_superuser:
            queryset.update(moderation_status=DonationPhoto.REJECTED)

    @admin.action(description="Re-run AI check on selected photos")
    def rerun_ai_check(self, request, queryset):
        if not request.user.is_superuser:
            return
        done = 0
        for photo in queryset:
            try:
                with photo.image.open("rb") as handle:
                    data = handle.read()
            except Exception:
                continue
            status, score = classify_image(data)
            photo.moderation_status, photo.moderation_score = status, score
            photo.save(update_fields=["moderation_status", "moderation_score"])
            done += 1
        self.message_user(request, f"AI check re-run on {done} photo(s).")


@admin.register(DonorProfile)
class DonorProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "mobile_number")
    search_fields = ("full_name", "mobile_number", "user__username")
