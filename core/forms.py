from django import forms
from .models import SuccessStory, StudyProfile


class SuccessStoryForm(forms.ModelForm):
    class Meta:
        model = SuccessStory
        fields = ["title", "category", "content", "tags"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Landed my first SWE internship!"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "content": forms.Textarea(attrs={"class": "form-control", "rows": 5, "placeholder": "Share your journey, study strategy, and what helped you succeed..."}),
            "tags": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., algorithms, consistency, interview"}),
        }


class StudyProfileForm(forms.ModelForm):
    class Meta:
        model = StudyProfile
        fields = ["bio", "study_level", "subjects_of_interest", "preferred_study_time", "study_goals"]
        widgets = {
            "bio": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Tell peers about yourself and your learning style..."}),
            "study_level": forms.Select(attrs={"class": "form-select"}),
            "subjects_of_interest": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Data Structures, Algorithms, Web Dev"}),
            "preferred_study_time": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Evenings 7–10 PM, Weekends"}),
            "study_goals": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "What are you preparing for?"}),
        }
