from .views import progress_map_for


def server_progress(request):
    return {"server_progress": progress_map_for(request.user)}
