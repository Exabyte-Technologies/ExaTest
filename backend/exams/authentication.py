from rest_framework.authentication import SessionAuthentication


class ExamSessionAuthentication(SessionAuthentication):
    def authenticate(self, request):
        # DRF normally skips CSRF for anonymous users. Guest attempts need it too.
        self.enforce_csrf(request)
        return super().authenticate(request)
