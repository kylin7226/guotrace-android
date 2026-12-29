"""Config flow: redroid address, app selection, connection test."""

from __future__ import annotations

import asyncio

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .adb import AdbShellTransport
from .appinfo import parse_packages
from .const import (
    APPS,
    CONF_APPS,
    CONF_COURIER_API_KEY,
    CONF_COURIER_CUSTOMER,
    CONF_COURIER_SERVICE,
    CONF_HOST,
    CONF_PORT,
    COURIER_SERVICES,
    DEFAULT_APPS,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DOMAIN,
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
)


class GuoTraceAndroidFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            transport = AdbShellTransport(
                user_input[CONF_HOST], int(user_input[CONF_PORT]))
            try:
                async with asyncio.timeout(10):
                    await transport.shell("getprop ro.product.model")
                    self._installed = parse_packages(
                        await transport.shell("pm list packages -3"))
            except (OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                await transport.close()
                await self.async_set_unique_id(
                    f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
                return await self.async_step_apps()
            finally:
                await transport.close()
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=DEFAULT_HOST): TextSelector(),
            vol.Required(CONF_PORT, default=DEFAULT_PORT): NumberSelector(
                NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=1, max=65535)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_apps(self, user_input=None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title=f"裹迹 Android · {self.context['unique_id']}",
                data={
                    CONF_HOST: self._host,
                    CONF_PORT: self._port,
                    CONF_APPS: user_input[CONF_APPS],
                },
            )
        self._host = self.context.get("unique_id", f"{DEFAULT_HOST}:{DEFAULT_PORT}").split(":")[0]
        self._port = int(self.context.get("unique_id",
                                          f"{DEFAULT_HOST}:{DEFAULT_PORT}").split(":")[1])
        installed = getattr(self, "_installed", set())
        options = [{"value": key, "label": spec["name"]}
                   for key, spec in APPS.items()
                   if not installed or spec["package"] in installed]
        default = [app for app in DEFAULT_APPS
                   if not installed
                   or APPS[app]["package"] in installed] or DEFAULT_APPS
        schema = vol.Schema({
            vol.Required(CONF_APPS, default=default): SelectSelector(
                SelectSelectorConfig(
                    options=options or [{"value": key, "label": spec["name"]}
                                        for key, spec in APPS.items()],
                    mode=SelectSelectorMode.DROPDOWN,
                    multiple=True,
                )
            ),
        })
        return self.async_show_form(step_id="apps", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return GuoTraceAndroidOptionsFlow()


class GuoTraceAndroidOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self.config_entry.options
        schema = vol.Schema({
            vol.Optional("poll_interval",
                         default=current.get("poll_interval", 15)): NumberSelector(
                NumberSelectorConfig(mode=NumberSelectorMode.BOX,
                                     min=MIN_POLL_INTERVAL, max=MAX_POLL_INTERVAL)),
            vol.Optional(CONF_COURIER_SERVICE,
                         default=current.get(CONF_COURIER_SERVICE, "off")): SelectSelector(
                SelectSelectorConfig(
                    options=[{"value": "off", "label": "关闭"},
                             *[{"value": key, "label": name}
                               for key, name in COURIER_SERVICES.items()]],
                    mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional(CONF_COURIER_CUSTOMER,
                         default=current.get(CONF_COURIER_CUSTOMER, "")): TextSelector(),
            vol.Optional(CONF_COURIER_API_KEY,
                         default=current.get(CONF_COURIER_API_KEY, "")): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
