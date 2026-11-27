from django import forms
from django.contrib.auth import authenticate


class StaffLoginForm(forms.Form):
    school_code = forms.CharField(label="رمز المدرسة", max_length=20)
    staff_number = forms.CharField(label="الرقم الوظيفي", max_length=20)
    password = forms.CharField(label="كلمة المرور", widget=forms.PasswordInput)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        self.user = authenticate(
            self.request,
            school_code=data["school_code"],
            staff_number=data["staff_number"],
            password=data["password"],
        )
        if self.user is None:
            raise forms.ValidationError("بيانات الدخول غير صحيحة.")
        return data
