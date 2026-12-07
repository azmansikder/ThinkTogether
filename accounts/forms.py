import re

from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from pathlib import Path
from .models import CustomUser

class SignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=100, required=True,
        widget=forms.TextInput(attrs={'placeholder': 'Full Name', 'class': 'form-control'}))
    email = forms.EmailField(required=True,
        widget=forms.EmailInput(attrs={'placeholder': 'Email', 'class': 'form-control'}))
    role = forms.ChoiceField(choices=CustomUser.ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-control'}))
    password1 = forms.CharField(label='Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Password', 'class': 'form-control'}))
    password2 = forms.CharField(label='Confirm Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Confirm Password', 'class': 'form-control'}))

    class Meta:
        model = CustomUser
        fields = ('first_name', 'email', 'role', 'password1', 'password2')

    # FIX: Added clean_email to check for existing users
    def clean_email(self):
        email = self.cleaned_data.get('email')
        # Check if username or email already exists to prevent IntegrityError
        if CustomUser.objects.filter(username=email).exists() or CustomUser.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists. Please log in.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['email']
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.role = self.cleaned_data['role']
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        widget=forms.EmailInput(attrs={'placeholder': 'Email', 'class': 'form-control'}))
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Password', 'class': 'form-control'}))


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
    )


class PasswordResetCodeForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
    )
    code = forms.CharField(
        min_length=6,
        max_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
        }),
    )
    new_password1 = forms.CharField(
        label='New password',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
    )
    new_password2 = forms.CharField(
        label='Confirm new password',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
    )

    def clean_code(self):
        code = self.cleaned_data['code']
        if not code.isdigit():
            raise forms.ValidationError('Enter the six-digit code from your email.')
        return code

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('new_password1') != cleaned_data.get('new_password2'):
            self.add_error('new_password2', 'The passwords do not match.')
        return cleaned_data


class ProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(max_length=100, required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=100, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}))
    bio = forms.CharField(required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4}))
    profile_picture = forms.ImageField(required=False,
        widget=forms.FileInput(attrs={'class': 'form-control'}))

    class Meta:
        model = CustomUser
        fields = ('first_name', 'last_name', 'bio', 'profile_picture')

    def clean_profile_picture(self):
        image = self.cleaned_data.get('profile_picture')
        if image:
            if Path(image.name).suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
                raise forms.ValidationError('Upload a JPG, PNG, or WEBP image.')
            if image.size > 4 * 1024 * 1024:
                raise forms.ValidationError('Profile images must be 4 MB or smaller.')
        return image


class BillingDetailsForm(forms.Form):
    full_name = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        max_length=50,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
    )
    phone = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'tel'}),
    )
    address = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'street-address'}),
    )

    def clean_phone(self):
        phone = re.sub(r'[\s\-()]', '', self.cleaned_data['phone'])
        if phone.startswith('+880'):
            phone = '0' + phone[4:]
        elif phone.startswith('880'):
            phone = '0' + phone[3:]
        if not re.fullmatch(r'01[3-9]\d{8}', phone):
            raise forms.ValidationError('Enter a valid Bangladeshi mobile number, for example 01XXXXXXXXX.')
        return phone
    city = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-level2'}),
    )
    postcode = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'postal-code'}),
    )


class InstitutionalInquiryForm(forms.Form):
    institution_name = forms.CharField(
        max_length=180,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    contact_email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )
    phone = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
    )