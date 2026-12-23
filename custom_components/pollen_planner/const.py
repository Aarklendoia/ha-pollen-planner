"""Names shared by the integration."""

from __future__ import annotations

DOMAIN = "pollen_planner"

# Set once (entry data).
CONF_INSEE = "insee"
CONF_COMMUNE = "commune"

# Adjustable (entry options).
CONF_THRESHOLD = "threshold"
CONF_EVENING = "evening_time"
CONF_NOTIFY = "notify_action"
CONF_ASK_SYMPTOMS = "ask_symptoms"

DEFAULT_THRESHOLD = 4
DEFAULT_EVENING = "20:00:00"
MAX_SYMPTOMS = 5
