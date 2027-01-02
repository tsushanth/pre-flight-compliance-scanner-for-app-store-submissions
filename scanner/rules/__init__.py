"""Registers all rule checks for the CLI to run.

Each rule module exposes a `run(project) -> list[Finding]` function.
"""

from . import account_deletion
from . import background_modes
from . import deprecated_apis
from . import guideline_2_1
from . import guideline_4_3
from . import iot_device
from . import login_services
from . import privacy_manifest
from . import transport_security
from . import ugc_moderation
from . import usage_descriptions
from . import usage_strings

RULES = [
    guideline_4_3,
    guideline_2_1,
    privacy_manifest,
    usage_strings,
    iot_device,
    ugc_moderation,
    usage_descriptions,
    account_deletion,
    background_modes,
    login_services,
    deprecated_apis,
    transport_security,
]
