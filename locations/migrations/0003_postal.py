import csv
from pathlib import Path

from django.db import migrations
from django.utils.text import slugify


def populate(apps, schema_editor):
    locations = apps.get_model("locations", "Location").objects.using(schema_editor.connection.alias)
    # Keep the original IDs and URLs of the Kolkata metro seed records.
    for area in ("Salt Lake", "New Town", "Dum Dum"):
        if not locations.filter(city="North 24 Parganas", area=area).exists():
            locations.filter(city="Kolkata", area=area, slug=slugify(area+" Kolkata")).update(city="North 24 Parganas")
    known = {(city, area.casefold()): pin for city, area, pin in locations.values_list("city", "area", "pincode")}
    slugs = set(locations.values_list("slug", flat=True))
    batch = []
    for district in ("Howrah", "Kolkata", "Hooghly", "North 24 Parganas", "South 24 Parganas"):
        path = Path(__file__).parents[1] / "postal" / (district.replace(" ", "_") + ".csv")
        with path.open(encoding="utf8") as data:
            for area, pin, lat, lon in csv.reader(data):
                key = district, area.casefold()
                if key in known:
                    if known[key] == pin:
                        continue
                    area += f" ({pin})"
                    key = district, area.casefold()
                    if key in known:
                        continue
                known[key] = pin
                base = slugify(f"{area} {district}")
                slug = base
                suffix = 1
                while slug in slugs:
                    suffix += 1
                    slug = f"{base}-{suffix}"
                slugs.add(slug)
                batch.append(locations.model(city=district, area=area, pincode=pin, slug=slug,
                                             latitude=lat or None, longitude=lon or None))
    locations.bulk_create(batch, batch_size=250)


class Migration(migrations.Migration):
    dependencies = [("locations", "0002_initial"), ("core", "0003_catalog")]
    operations = [migrations.RunPython(populate, migrations.RunPython.noop)]
