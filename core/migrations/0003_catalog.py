"""Populate reference choices only. Never create users or sample tutors."""
from django.db import migrations
from django.utils.text import slugify

SUBJECTS = {
    "School": ["Mathematics", "Physics", "Chemistry", "Biology", "English", "Bengali", "History", "Geography"],
    "College": ["Accounts", "Economics", "Business Studies"],
    "Programming": ["Computer Science"],
}

BOARDS = ["CBSE", "ICSE", "WBBSE", "WBCHSE", "NIOS"]

CLASSES = [f"Class {i}" for i in range(5, 13)] + ["Graduation"]

LOCATIONS = [
    ("Howrah", "Shibpur", "711102", 22.5675, 88.3117),
    ("Howrah", "Howrah Maidan", "711101", 22.5830, 88.3410),
    ("Howrah", "Santragachi", "711104", 22.5750, 88.2900),
    ("Howrah", "Bally", "711201", 22.6450, 88.3580),
    ("Howrah", "Liluah", "711204", 22.6270, 88.3420),
    ("Howrah", "Belur", "711202", 22.6310, 88.3150),
    ("Howrah", "Salkia", "711106", 22.6040, 88.3190),
    ("Kolkata", "Salt Lake", "700091", 22.5860, 88.4170),
    ("Kolkata", "New Town", "700156", 22.6010, 88.4790),
    ("Kolkata", "Ballygunge", "700019", 22.5270, 88.3660),
    ("Kolkata", "Dum Dum", "700074", 22.6200, 88.3960),
    ("Kolkata", "Behala", "700034", 22.4990, 88.3100),
]


def populate(apps, schema_editor):
    category = apps.get_model("core", "SubjectCategory")
    subject = apps.get_model("core", "Subject")
    board = apps.get_model("core", "Board")
    level = apps.get_model("core", "ClassLevel")
    location = apps.get_model("locations", "Location")
    for group, names in SUBJECTS.items():
        cat, _ = category.objects.get_or_create(name=group, defaults={"slug": slugify(group)})
        for name in names:
            subject.objects.get_or_create(name=name, defaults={"slug": slugify(name), "category": cat})
    for name in BOARDS:
        board.objects.get_or_create(name=name, defaults={"slug": slugify(name)})
    for i, name in enumerate(CLASSES):
        level.objects.get_or_create(name=name, defaults={"slug": slugify(name), "order": i})
    for city, area, pin, lat, lon in LOCATIONS:
        location.objects.get_or_create(city=city, area=area, defaults={
            "slug": slugify(f"{area} {city}"), "pincode": pin, "latitude": lat, "longitude": lon,
        })


class Migration(migrations.Migration):
    dependencies = [("core", "0002_stored_upload"), ("locations", "0001_initial")]
    operations = [migrations.RunPython(populate, migrations.RunPython.noop)]
