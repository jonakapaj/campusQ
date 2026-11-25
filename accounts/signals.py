from typing import Any

from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.http import HttpRequest

from accounts.models import StudentProfile, User
from universities.domains import university_for_email


@receiver(email_confirmed)
def link_university(
    sender: object, request: HttpRequest, email_address: EmailAddress, **kwargs: Any
) -> None:
    """Link the user to their university once they have proven they own the address.

    Doing this only after verification means an unknown .edu.al domain becomes a
    PENDING university for admins to review only when a real person controls it.
    """
    user = email_address.user
    university = university_for_email(email_address.email)
    if university is not None and user.university_id != university.pk:
        user.university = university
        user.save(update_fields=["university"])


@receiver(post_delete, sender=User)
def delete_avatar_file(sender: type[User], instance: User, **kwargs: Any) -> None:
    for field in (instance.avatar, instance.avatar_small):
        if field:
            field.delete(save=False)


@receiver(post_save, sender=User)
def create_student_profile(
    sender: type[User], instance: User, created: bool, **kwargs: Any
) -> None:
    # Everyone signs up as a student; professors get their profile on approval.
    if created and instance.role == User.Role.STUDENT:
        StudentProfile.objects.get_or_create(user=instance)
