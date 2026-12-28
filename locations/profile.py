from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render

from .search import active


class AreaForm(forms.Form):
    location = forms.ModelChoiceField(queryset=active(), label="Preferred area",
                                      widget=forms.Select(attrs={"class": "form-select"}))


def edit_area(request, profile, field, template):
    form = AreaForm(request.POST if request.method == "POST" else None,
                    initial={"location": getattr(profile, field + "_id")})
    if request.method == "POST" and form.is_valid():
        setattr(profile, field, form.cleaned_data["location"])
        profile.save(update_fields=[field])
        messages.success(request, "Your preferred area has been updated.")
        return redirect(request.resolver_match.view_name)
    return render(request, template, {"profile": profile, "area_form": form})
