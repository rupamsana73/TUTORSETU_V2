"""Postal lookup runs locally. Distance is between reference points, not homes."""
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_safe

from tutors.services import haversine_km
from .models import Location

DISTRICTS = ("Howrah", "Kolkata", "North 24 Parganas", "South 24 Parganas", "Hooghly")
RADII = ("2", "5", "10", "20")


def active():
    return Location.objects.filter(is_deleted=False, is_active=True)


@require_safe
@cache_control(public=True, max_age=3600)
def catalog(request):
    return JsonResponse({"areas": list(active().values_list("area", "city", "pincode"))})


def scope(params):
    district = params.get("district", "").strip()[:100]
    area = params.get("area", "").strip()[:125]
    radius = params.get("radius", "")
    radius = radius if radius in RADII else ""
    context = dict(districts=DISTRICTS, radii=RADII, district=district, area=area, radius=radius)
    places = active()
    if district:
        places = places.filter(city=district)
    if not area:
        if radius:
            context["area_note"] = "Choose an area or PIN to measure distance."
        return (places if district else None), context
    name, _, pin = area.rpartition(" · ")
    if name and pin.isdigit():
        places = places.filter(area__iexact=name, pincode=pin)
    elif area.isdigit():
        places = places.filter(pincode__startswith=area)
    else:
        places = places.filter(area__icontains=area)
    if radius:
        points = list(places.values_list("pk", "latitude", "longitude")[:2])
        if len(points) != 1:
            context["area_note"] = "Pick one suggested area for distance. Showing matching areas only."
        elif None in points[0]:
            context["area_note"] = "No map point available. Showing this area only."
        else:
            pk, lat, lon = points[0]
            # Bound the candidate set before applying the great-circle check.
            km = int(radius)
            candidates = active().filter(latitude__range=(float(lat)-km/109, float(lat)+km/109),
                                         longitude__range=(float(lon)-km/99, float(lon)+km/99))
            ids = [i for i, x, y in candidates.values_list("pk", "latitude", "longitude")
                   if haversine_km(lat, lon, x, y) <= km]
            places = active().filter(pk__in=ids)
            context["area_note"] = f"Within about {km} km of the area point, including nearby districts. Unmapped areas excluded."
    return places, context


def in_coverage(tutors, places):
    return tutors.filter(Q(city__in=places) | Q(teaching_areas__location__in=places)).distinct()
