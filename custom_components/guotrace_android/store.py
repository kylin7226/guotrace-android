"""Per-parcel notes, follows and hidden state, persisted in .storage."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_KEY = f"{DOMAIN}.state"
STORAGE_VERSION = 1
NOTE_LIMIT = 120

DATA_STATE = "state"


class ParcelState:
    """Notes/follows/hidden keyed by parcel_id (waybill), shared across apps."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        self.notes: dict[str, str] = dict(saved.get("notes", {}))
        self.follows: dict[str, bool] = dict(saved.get("follows", {}))
        self.hidden: dict[str, bool] = dict(saved.get("hidden", {}))

    async def _save(self) -> None:
        await self._store.async_save({
            "notes": self.notes, "follows": self.follows, "hidden": self.hidden,
        })

    async def async_set_note(self, parcel_id: str, note: str) -> None:
        text = str(note or "").strip()[:NOTE_LIMIT]
        if text:
            self.notes[parcel_id] = text
        else:
            self.notes.pop(parcel_id, None)
        await self._save()

    async def async_set_follow(self, parcel_id: str, follow: bool | None) -> None:
        if follow is None:
            self.follows.pop(parcel_id, None)
        else:
            self.follows[parcel_id] = bool(follow)
        await self._save()

    async def async_set_hidden(self, parcel_id: str, hidden: bool | None) -> None:
        if hidden is None:
            self.hidden.pop(parcel_id, None)
        else:
            self.hidden[parcel_id] = bool(hidden)
        await self._save()


async def async_get_state(hass: HomeAssistant) -> ParcelState:
    domain = hass.data.setdefault(DOMAIN, {})
    state = domain.get(DATA_STATE)
    if state is None:
        state = domain[DATA_STATE] = ParcelState(hass)
        await state.async_load()
    return state
