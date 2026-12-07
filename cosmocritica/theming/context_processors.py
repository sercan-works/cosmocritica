from .services import active_theme


def theme(request):
    return {"theme": active_theme()}
