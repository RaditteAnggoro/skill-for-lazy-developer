SECRET_KEY = "local-dev-only"
ROOT_URLCONF = "library.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

INSTALLED_APPS = [
    "rest_framework",
    "catalog",
    "lending",
]

DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": "library"}}

CELERY_BEAT_SCHEDULE = {
    "nightly-fines": {"task": "lending.tasks.assess_overdue_fines", "schedule": 86400.0},
}
