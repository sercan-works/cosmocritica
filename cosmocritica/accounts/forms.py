from allauth.account.forms import LoginForm as AllauthLoginForm
from allauth.account.forms import SignupForm as AllauthSignupForm
from django import forms
from django.utils.translation import gettext_lazy as _
from unfold.forms import UserChangeForm as UnfoldUserChangeForm
from unfold.forms import UserCreationForm as UnfoldUserCreationForm

from .models import User


class AdminUserCreationForm(UnfoldUserCreationForm):
    class Meta:
        model = User
        fields = ("email",)


class AdminUserChangeForm(UnfoldUserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


def _password_labels(form, **labels) -> None:
    """allauth's and Django's Turkish catalogues say "Parola" and "Şifre"; the site says "Şifre"."""
    for name, label in labels.items():
        if name in form.fields:
            form.fields[name].label = label
            form.fields[name].widget.attrs["placeholder"] = label


class LoginForm(AllauthLoginForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _password_labels(self, password=_("Şifre"))


class SignupForm(AllauthSignupForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _password_labels(self, password1=_("Şifre"), password2=_("Şifre (tekrar)"))


class AccountSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("display_name", "marketing_opt_in")
        labels = {
            "display_name": _("Görünen ad"),
            "marketing_opt_in": _("Yeni özellikler ve içerikler hakkında e-posta almak istiyorum"),
        }
        help_texts = {
            "display_name": _("Panelde ve e-postalarda size böyle hitap ederiz. Boş bırakabilirsiniz."),
            "marketing_opt_in": _(
                "İsteğe bağlıdır; dilediğiniz an buradan geri alabilirsiniz. Ayrıntılar Açık Rıza Metni'nde."
            ),
        }


class DeleteAccountForm(forms.Form):
    """Asks for the password (or, for accounts without one, the e-mail address) once more."""

    password = forms.CharField(
        label=_("Şifreniz"),
        strip=False,
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    email = forms.EmailField(label=_("E-posta adresiniz"), required=False)
    confirm = forms.BooleanField(
        label=_("Hesabımın, kişilerimin ve haritalarımın kalıcı olarak silineceğini anlıyorum."),
        error_messages={"required": _("Devam etmek için kutuyu işaretleyin.")},
    )

    def __init__(self, *args, user: User, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user.has_usable_password():
            del self.fields["email"]
            self.fields["password"].required = True
        else:
            del self.fields["password"]
            self.fields["email"].required = True

    def clean_password(self):
        password = self.cleaned_data.get("password", "")
        if not self.user.check_password(password):
            raise forms.ValidationError(_("Şifre doğru değil."), code="invalid_password")
        return password

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email != self.user.email:
            raise forms.ValidationError(
                _("E-posta adresi hesabınızınkiyle aynı değil."), code="email_mismatch"
            )
        return email
