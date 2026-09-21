from accounts.models import User
from .models import Student


STAFF_ROLES = (User.Role.ADMIN, User.Role.TEACHER, User.Role.GUIDANCE)


def is_staff(user):
    return user.is_authenticated and user.role in STAFF_ROLES


def visible_students(user):
    if is_staff(user):
        return Student.objects.all()
    if user.is_authenticated and user.role == User.Role.PARENT:
        guardian = getattr(user, "guardian_profile", None)
        if guardian is not None:
            return guardian.students.all()
        return Student.objects.none()
    if user.is_authenticated and user.role == User.Role.STUDENT:
        return Student.objects.filter(user=user)
    return Student.objects.none()


def can_view_student(user, student):
    if is_staff(user):
        return True
    if student is None:
        return False
    if user.is_authenticated and user.role == User.Role.PARENT:
        guardian = getattr(user, "guardian_profile", None)
        return guardian is not None and guardian.students.filter(pk=student.pk).exists()
    if user.is_authenticated and user.role == User.Role.STUDENT:
        return student.user_id == user.pk
    return False