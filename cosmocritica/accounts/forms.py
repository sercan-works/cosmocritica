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
