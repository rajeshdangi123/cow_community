from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from decimal import Decimal, InvalidOperation
from django.http import FileResponse, Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from datetime import timedelta

from .models import Donation, DonationPhoto
from .forms import DonorSignUpForm

from django.http import HttpResponse
from django.contrib.auth import get_user_model
from django.views.decorators.csrf import csrf_exempt
import os
import mimetypes

@csrf_exempt
def create_admin(request):
    if request.method != "POST":
        return HttpResponse("Only POST request allowed", status=405)

    token = request.headers.get("X-Admin-Token")
    expected_token = os.environ.get("ADMIN_CREATION_TOKEN")

    if not expected_token or token != expected_token:
        return HttpResponse("Unauthorized", status=401)

    User = get_user_model()

    username = "chatukheda"
    password = request.POST.get("password")
    email = "admin@example.com"

    if not password:
        return HttpResponse("Password required", status=400)

    if User.objects.filter(username=username).exists():
        return HttpResponse("Admin already exists")

    User.objects.create_superuser(
        username=username,
        email=email,
        password=password
    )
    return HttpResponse("Superuser created successfully")


def serve_stored_image(field_file):
    """Send the image to the browser. With Cloudinary, redirect to its CDN URL;
    on local disk, stream the file with the correct image content type."""
    if os.environ.get("CLOUDINARY_URL"):
        return redirect(field_file.url)
    content_type = mimetypes.guess_type(field_file.name)[0] or "image/jpeg"
    try:
        return FileResponse(field_file.open("rb"), content_type=content_type)
    except FileNotFoundError as error:
        raise Http404 from error


def active_wall_donations():
    cutoff = timezone.now() - timedelta(hours=24)
    return Donation.objects.filter(created_at__gt=cutoff)


@ensure_csrf_cookie
def csrf_refresh(request):
    return JsonResponse({"csrfToken": get_token(request)})


def home(request):
    active_donations = active_wall_donations()
    approved_donations = active_donations.filter(is_approved=True)
    visible_donations = active_donations.filter(is_hidden=False)
    if request.user.is_superuser:
        donations = visible_donations.select_related("donor")
    else:
        donations = approved_donations.filter(is_hidden=False).select_related("donor")
    total_donations = approved_donations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    daily_totals = []
    person_totals = []
    donation_details = []
    all_donation_total = Decimal("0.00")
    if request.user.is_superuser:
        stored_donations = Donation.objects.all()
        all_donation_total = stored_donations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        daily_totals = list(
            stored_donations.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by("-day")
        )
        person_totals = list(
            stored_donations.values(
                "donor_id",
                "donor__username",
                "donor__donor_profile__full_name",
            )
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by("-total", "donor__username")
        )
        donation_details = list(
            stored_donations.select_related("donor", "donor__donor_profile")
            .order_by("-created_at")
        )
    return render(request, "layout/home.html", {
        "donations": donations,
        "total_donations": total_donations,
        "donor_count": donations.values("donor").distinct().count(),
        "daily_totals": daily_totals,
        "person_totals": person_totals,
        "donation_details": donation_details,
        "all_donation_total": all_donation_total,
    })


@login_required
@require_POST
def verify_donation(request, donation_id):
    if not request.user.is_superuser:
        raise Http404
    donation = Donation.objects.filter(pk=donation_id, is_hidden=False).first()
    if donation:
        donation.is_approved = True
        donation.save(update_fields=["is_approved"])
        messages.success(request, "Donation verified and published.")
    return redirect("home")


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = DonorSignUpForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome to Go Seva Samiti!")
        return redirect("home")
    return render(request, "layout/signup.html", {"form": form})


@login_required
def donate(request):
    if request.method == "POST":
        amount = request.POST.get("amount", "").strip()
        message = request.POST.get("message", "").strip()
        photos = request.FILES.getlist("photos")
        errors = []
        try:
            amount_value = Decimal(amount)
            if not amount_value.is_finite() or amount_value <= 0 or amount_value > Decimal("10000000"):
                errors.append("Enter an amount greater than ₹0 and no more than ₹1,00,00,000.")
        except (InvalidOperation, ValueError):
            errors.append("Enter a valid donation amount.")
            amount_value = Decimal("0.00")
        if len(photos) > 8:
            errors.append("You can upload up to 8 photos at a time.")
        for photo in photos:
            if not photo.content_type or not photo.content_type.startswith("image/"):
                errors.append("Please upload image files only.")
                break
            if photo.size > 5 * 1024 * 1024:
                errors.append("Each photo must be 5 MB or smaller.")
                break
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, "layout/donate.html")
        donation = Donation.objects.create(
            donor=request.user,
            amount=amount_value,
            message=message,
        )
        for photo in photos:
            DonationPhoto.objects.create(donation=donation, image=photo)
        messages.success(request, "Thank you! Your donation entry is pending review and will appear after the Go Seva Samiti team approves it.")
        return redirect("home")
    return render(request, "layout/donate.html")


@login_required
@require_POST
def delete_donation(request, donation_id):
    donation = Donation.objects.filter(pk=donation_id, donor=request.user).first()
    if donation:
        if donation.photo:
            donation.photo.delete(save=True)
        for photo in donation.photos.all():
            photo.image.delete(save=False)
            photo.delete()
        donation.is_hidden = True
        donation.save(update_fields=["is_hidden"])
        messages.success(request, "Your donation entry was removed from the community wall. The amount is kept for admin records.")
    else:
        messages.error(request, "Donation entry not found.")
    return redirect("home")


def donation_photo(request, donation_id):
    donation = active_wall_donations().filter(pk=donation_id).first()
    if donation and (donation.is_hidden or (not donation.is_approved and not request.user.is_staff)):
        donation = None
    if not donation or not donation.photo:
        raise Http404
    return serve_stored_image(donation.photo)


def donation_gallery_photo(request, photo_id):
    cutoff = timezone.now() - timedelta(hours=24)
    photo = DonationPhoto.objects.select_related("donation").filter(
        pk=photo_id,
        donation__created_at__gt=cutoff,
    ).first()
    if photo and (photo.donation.is_hidden or (not photo.donation.is_approved and not request.user.is_staff)):
        photo = None
    if not photo:
        raise Http404
    return serve_stored_image(photo.image)
