from django.apps import AppConfig


class CodeMapConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'code_map'

    def ready(self):
        # Import signals to connect them
        import code_map.signals  # noqa
