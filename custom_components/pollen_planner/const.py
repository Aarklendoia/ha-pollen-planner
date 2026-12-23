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
CONF_POLLENS = "pollens"

DEFAULT_THRESHOLD = 4
DEFAULT_EVENING = "20:00:00"
DEFAULT_POLLENS = ["grass"]
MAX_SYMPTOMS = 5
