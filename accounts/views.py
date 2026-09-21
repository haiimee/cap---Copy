from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView

from .decorators import RoleRequiredMixin
from .forms import AccountCreateForm
from .models import User


def home(request):
    if request.user.is_authenticated:
        if request.user.role == User.Role.STUDENT:
            return redirect("student_dashboard")
        if request.user.role == User.Role.PARENT:
            return redirect("parent_dashboard")
        return redirect("dashboard")
    return render(request, "home.html")


class UserAdminMixin(RoleRequiredMixin):
    roles = (User.Role.ADMIN,)


class UserListView(UserAdminMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 40

    def get_queryset(self):
        return User.objects.order_by("-is_active", "role", "username")


class UserCreateView(UserAdminMixin, CreateView):
    model = User
    form_class = AccountCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("user_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        from analytics.activity import log_activity

        log_activity(
            self.request.user,
            "user.created",
            f"{self.object.username} ({self.object.get_role_display()})",
        )
        return response