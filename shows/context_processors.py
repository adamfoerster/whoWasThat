from accounts.models import user_is_confirmed

from .views import progress_map_for


def server_progress(request):
    return {"server_progress": progress_map_for(request.user)}


def photo_suggestions(request):
    """`can_suggest_photos`: confirmed email. Lazy and memoized, so pages that never ask pay nothing."""
    cache = {}

    def can_suggest_photos():
        if "value" not in cache:
            cache["value"] = user_is_confirmed(request.user)
        return cache["value"]

    return {"can_suggest_photos": can_suggest_photos}
