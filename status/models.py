
from django.conf import settings
from django.db import models
from django.conf import settings


class DonorProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="donor_profile")
    full_name = models.CharField(max_length=150)
    mobile_number = models.CharField(max_length=20, unique=True)
    photo = models.FileField(upload_to="donors/", blank=True)

    def __str__(self):
        return self.full_name


class Donation(models.Model):
    donor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="donations")
    amount = models.DecimalField("Donation amount (₹)", max_digits=10, decimal_places=2)
    payment_reference = models.CharField(max_length=80, blank=True, null=True, unique=True, verbose_name="UPI transaction ID / UTR")
    message = models.TextField(blank=True)
    photo = models.FileField(upload_to="donations/", blank=True)
    is_approved = models.BooleanField(
        default=False,
        verbose_name="Verified by admin",
        help_text="Approve only after checking the stated amount and every submitted photo.",
    )
    is_hidden = models.BooleanField(default=False, help_text="Donor removed this entry from the public wall.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Donation by {self.donor} — ₹{self.amount}"


class DonationPhoto(models.Model):
    donation = models.ForeignKey(Donation, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField(upload_to="donations/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Photo for donation #{self.donation_id}"
