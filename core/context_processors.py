def theme_context(request):
    """Add theme information to all templates"""
    return {
        "current_theme": request.session.get("theme", "dark"),
    }


def navbar_context(request):
    """Provide global navbar counts for authenticated users"""
    pending_count = 0
    if request.user.is_authenticated:
        from .models import StudyPartnerRequest
        pending_count = StudyPartnerRequest.objects.filter(
            to_user=request.user, status="pending"
        ).count()
    return {
        "pending_partner_requests_count": pending_count,
    }
