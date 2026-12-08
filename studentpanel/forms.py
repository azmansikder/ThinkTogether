from django import forms
from django.core.exceptions import ValidationError
from .models import Project, Message


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ('title', 'description', 'field', 'status')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Project Title'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Describe your project...'}),
            'field': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Machine Learning, Biology'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
        }


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ('content',)
        widgets = {
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Write a message...',
                'rows': 1,
            }),
        }

    def clean_content(self):
        content = self.cleaned_data['content'].strip()
        if not content:
            raise ValidationError('Write a message before sending.')
        return content


class CollaborationRequestForm(forms.Form):
    topic = forms.CharField(
        max_length=250,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Proposed topic or idea'}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Describe your interest and plan'}),
    )
