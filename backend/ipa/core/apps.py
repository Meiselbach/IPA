from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    name = "ipa.core"
    label = "core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from ipa.core.grants import on_post_migrate

        post_migrate.connect(on_post_migrate, dispatch_uid="ipa.core.grants")
