"""The evening message (tomorrow's risk, the symptoms of the day) and the alert if it worsens."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import const
from .coordinator import PollenConfigEntry, PollenCoordinator
from .engine import DayRisk, should_alert

_LOGGER = logging.getLogger(__name__)

EVENT_ACTION = "mobile_app_notification_action"
# No alert during the day before this.
MORNING = time(7)
# Symptoms are asked from this level on: below, nearly every evening would bring a message.
ASK_FROM_LEVEL = 2

TEXTS: dict[str, dict[str, Any]] = {
    "en": {
        "levels": ("very low", "low", "moderate", "high", "very high", "extremely high"),
        "title": "Grass pollen",
        "title_many": "Pollen",
        "tomorrow": "Tomorrow: {level} risk ({value}/6).",
        "today": "The risk is now {level} today ({value}/6).",
        "by": "{text} Mostly {pollen}.",
        "pollens": {
            "grass": "grass",
            "birch": "birch",
            "alder": "alder",
            "olive": "olive",
            "ragweed": "ragweed",
            "mugwort": "mugwort",
        },
        "ask": "How were your symptoms today?",
        "scores": ("0 – none", "1", "2", "3", "4", "5 – severe"),
    },
    "fr": {
        "levels": ("très faible", "faible", "modéré", "élevé", "très élevé", "extrêmement élevé"),
        "title": "Pollens de graminées",
        "title_many": "Pollens",
        "tomorrow": "Demain : risque {level} ({value}/6).",
        "today": "Le risque est maintenant {level} aujourd'hui ({value}/6).",
        "by": "{text} Surtout : {pollen}.",
        "pollens": {
            "grass": "graminées",
            "birch": "bouleau",
            "alder": "aulne",
            "olive": "olivier",
            "ragweed": "ambroisie",
            "mugwort": "armoise",
        },
        "ask": "Tes symptômes aujourd'hui ?",
        "scores": ("0 – aucun", "1", "2", "3", "4", "5 – sévères"),
    },
}


class Announcer:
    def __init__(self, hass: HomeAssistant, entry: PollenConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self._coordinator: PollenCoordinator = entry.runtime_data
        self._journal = self._coordinator.journal
        options = entry.options
        self._threshold = int(options.get(const.CONF_THRESHOLD, const.DEFAULT_THRESHOLD))
        self._evening = time.fromisoformat(options.get(const.CONF_EVENING, const.DEFAULT_EVENING))
        self._notify: str | None = options.get(const.CONF_NOTIFY)
        self._ask: bool = options.get(const.CONF_ASK_SYMPTOMS, True)
        self._texts = TEXTS.get(hass.config.language[:2], TEXTS["en"])
        self._prefix = f"POLLEN_PLANNER|{entry.entry_id}|"

    @callback
    def async_start(self) -> None:
        if not self._notify:
            return
        evening = self._evening
        for unsubscribe in (
            async_track_time_change(
                self._hass, self._async_evening, evening.hour, evening.minute, evening.second
            ),
            self._hass.bus.async_listen(EVENT_ACTION, self._async_answer),
            self._coordinator.async_add_listener(self._updated),
        ):
            self._entry.async_on_unload(unsubscribe)

    @property
    def _several(self) -> bool:
        return len(self._coordinator.pollens) > 1

    def _say(self, key: str, risk: DayRisk) -> str:
        level = self._texts["levels"][risk.level - 1]
        text = self._texts[key].format(level=level, value=risk.level)
        if not self._several:
            return text
        return self._texts["by"].format(text=text, pollen=self._texts["pollens"][risk.pollen])

    async def _async_send(self, message: str, tag: str, asked: date | None = None) -> bool:
        assert self._notify
        title = self._texts["title_many" if self._several else "title"]
        call: dict[str, Any] = {"title": title, "message": message}
        # Only the Companion app knows these.
        if self._notify.startswith("mobile_app_"):
            call["data"] = {"tag": f"{const.DOMAIN}_{self._entry.entry_id}_{tag}"}
            if asked:
                call["data"]["actions"] = [
                    {"action": f"{self._prefix}{asked.isoformat()}|{score}", "title": title}
                    for score, title in enumerate(self._texts["scores"])
                ]
        try:
            await self._hass.services.async_call("notify", self._notify, call, blocking=True)
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning("Cannot notify through notify.%s: %s", self._notify, err)
            return False
        return True

    async def _async_evening(self, _: datetime) -> None:
        today = dt_util.now().date()
        tomorrow = today + timedelta(days=1)
        lines, asked = [], None
        risk = self._coordinator.risk(1)
        alert = should_alert(risk, self._threshold, None)
        if alert and risk:
            lines.append(self._say("tomorrow", risk))
        current = self._coordinator.risk()
        if (
            self._ask
            and current
            and current.level >= ASK_FROM_LEVEL
            and self._journal.score(today) is None
        ):
            lines.append(self._texts["ask"])
            asked = today
        if lines and await self._async_send("\n".join(lines), "evening", asked) and alert and risk:
            await self._journal.async_announced(tomorrow, risk.level)

    @callback
    def _updated(self) -> None:
        self._entry.async_create_task(self._hass, self._async_worse(), "pollen alert")

    async def _async_worse(self) -> None:
        """New data: say it if today is worse than what was announced."""
        now = dt_util.now()
        risk = self._coordinator.risk()
        announced = self._journal.announced.get(now.date().isoformat())
        if (
            risk
            and MORNING <= now.time() < self._evening
            and should_alert(risk, self._threshold, announced)
            and await self._async_send(self._say("today", risk), "today")
        ):
            await self._journal.async_announced(now.date(), risk.level)

    async def _async_answer(self, event: Event) -> None:
        """A score tapped on the notification: noted for the day it was asked for."""
        action = str(event.data.get("action", ""))
        if not action.startswith(self._prefix):
            return
        try:
            day_text, score_text = action.removeprefix(self._prefix).split("|")
            day, score = date.fromisoformat(day_text), int(score_text)
        except ValueError:
            return
        if 0 <= score <= const.MAX_SYMPTOMS:
            await self._journal.async_note(
                day, score, self._coordinator.data.days.get(day), self._coordinator.day_pollens(day)
            )
            self._coordinator.async_update_listeners()
