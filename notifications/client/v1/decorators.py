from django.http import JsonResponse
from functools import wraps

def login_required_ajax(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        print(request.user)
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Unauthorized'}, status=401)
        return view_func(request, *args, **kwargs)
    return wrapper