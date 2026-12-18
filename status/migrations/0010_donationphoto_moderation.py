from django.db import migrations, models


def mark_existing_photos(apps, schema_editor):
    DonationPhoto = apps.get_model("status", "DonationPhoto")
    # Photos of donations already approved by an admin were reviewed by a person.
    DonationPhoto.objects.filter(donation__is_approved=True).update(moderation_status="safe")


class Migration(migrations.Migration):

    dependencies = [
        ("status", "0009_donation_payment_reference"),
    ]

    operations = [
        migrations.AddField(
            model_name="donationphoto",
            name="moderation_status",
            field=models.CharField(
                choices=[("pending", "Pending"), ("safe", "Safe"), ("rejected", "Rejected")],
                default="pending",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="donationphoto",
            name="moderation_score",
            field=models.FloatField(blank=True, help_text="AI nudity score, 0 to 1", null=True),
        ),
        migrations.AlterField(
            model_name="donation",
            name="is_approved",
            field=models.BooleanField(
                default=False,
                help_text="Approve only after checking that the payment was received. Photos are checked automatically.",
                verbose_name="Verified by admin",
            ),
        ),
        migrations.RunPython(mark_existing_photos, migrations.RunPython.noop),
    ]
