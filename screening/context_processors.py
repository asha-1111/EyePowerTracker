PUBLIC_URL_NAMES = {
    'home',
    'about',
    'how_it_works',
    'screening_overview',
    'privacy',
    'terms',
    'medical_disclaimer',
    'contact',
    'login',
    'register',
    'password_reset',
    'password_reset_done',
    'password_reset_confirm',
    'password_reset_complete',
}


def portal_layout(request):
    url_name = ''
    if getattr(request, 'resolver_match', None):
        url_name = request.resolver_match.url_name or ''
    show_sidebar = bool(
        getattr(request, 'user', None)
        and request.user.is_authenticated
        and url_name not in PUBLIC_URL_NAMES
    )
    return {'show_portal_sidebar': show_sidebar}
