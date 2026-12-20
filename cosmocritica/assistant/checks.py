"""The preselected model has to be one the price table knows."""

from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.compatibility)
def assistant_model_listed(app_configs, **kwargs):
    conf = settings.COSMO_ASSISTANT
    if conf["model"] in conf["models"]:
        return []
    listed = ", ".join(conf["models"])
    return [
        Error(
            f"COSMO_ASSISTANT_MODEL is {conf['model']!r}, which is not in COSMO_ASSISTANT['models'].",
            hint=f"Use one of: {listed}. A new model needs its label and prices added there.",
            id="assistant.E001",
        )
    ]
