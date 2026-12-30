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
    CONF_APK_SOURCES,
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

    async def _probe(self, host: str, port: int) -> dict[str, str]:
        """Connect, verify the device and read its installed user packages."""
        errors: dict[str, str] = {}
        transport = AdbShellTransport(host, port)
        try:
            async with asyncio.timeout(10):
                await transport.shell("getprop ro.product.model")
                self._installed = parse_packages(
                    await transport.shell("pm list packages -3"))
        except (OSError, TimeoutError):
            errors["base"] = "cannot_connect"
        finally:
            await transport.close()
        return errors

    def _apps_schema(self, default: list[str]) -> vol.Schema:
        installed = getattr(self, "_installed", set())
        available = [(key, spec) for key, spec in APPS.items()
                     if not installed or spec["package"] in installed]
        options = [{"value": key, "label": spec["name"]}
                   for key, spec in available]
        allowed = {key for key, _ in available} or set(APPS)
        default = [app for app in default if app in allowed]
        return vol.Schema({
            vol.Required(CONF_APPS, default=default): SelectSelector(
                SelectSelectorConfig(
                    options=options or [{"value": key, "label": spec["name"]}
                                        for key, spec in APPS.items()],
                    mode=SelectSelectorMode.DROPDOWN,
                    multiple=True,
                )
            ),
        })

    async def async_step_user(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host, port = user_input[CONF_HOST], int(user_input[CONF_PORT])
            errors = await self._probe(host, port)
            if not errors:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                self._host, self._port = host, port
                return await self.async_step_apps()
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=DEFAULT_HOST): TextSelector(),
            vol.Required(CONF_PORT, default=DEFAULT_PORT): NumberSelector(
                NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=1, max=65535)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input=None) -> FlowResult:
        """Change host/port (e.g. wireless-debugging port) and apps in place."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host, port = user_input[CONF_HOST], int(user_input[CONF_PORT])
            errors = await self._probe(host, port)
            if not errors:
                existing = self.hass.config_entries.async_entry_for_domain_unique_id(
                    DOMAIN, f"{host}:{port}")
                if existing is not None and existing.entry_id != entry.entry_id:
                    errors["base"] = "already_configured"
                else:
                    self._reconfigure_entry = entry
                    self._host, self._port = host, port
                    return await self.async_step_reconfigure_apps()
        schema = vol.Schema({
            vol.Required(CONF_HOST,
                         default=entry.data.get(CONF_HOST, DEFAULT_HOST)): TextSelector(),
            vol.Required(CONF_PORT,
                         default=entry.data.get(CONF_PORT, DEFAULT_PORT)): NumberSelector(
                NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=1, max=65535)),
        })
        return self.async_show_form(step_id="reconfigure",
                                    data_schema=schema, errors=errors)

    async def async_step_reconfigure_apps(self, user_input=None) -> FlowResult:
        entry = self._reconfigure_entry
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_APPS):
                errors["base"] = "no_apps"
            else:
                host, port = self._host, self._port
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=f"{host}:{port}",
                    title=f"裹迹 Android · {host}:{port}",
                    data_updates={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_APPS: user_input[CONF_APPS],
                    },
                )
        current = list(entry.data.get(CONF_APPS, DEFAULT_APPS))
        return self.async_show_form(
            step_id="reconfigure_apps",
            data_schema=self._apps_schema(current), errors=errors)

    async def async_step_apps(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_APPS):
                errors["base"] = "no_apps"
            else:
                return self.async_create_entry(
                    title=f"裹迹 Android · {self._host}:{self._port}",
                    data={
                        CONF_HOST: self._host,
                        CONF_PORT: self._port,
                        CONF_APPS: user_input[CONF_APPS],
                    },
                )
        installed = getattr(self, "_installed", set())
        default = [app for app in DEFAULT_APPS
                   if not installed or APPS[app]["package"] in installed]
        return self.async_show_form(
            step_id="apps", data_schema=self._apps_schema(default),
            errors=errors)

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
            vol.Optional(CONF_APK_SOURCES,
                         default=current.get(CONF_APK_SOURCES, "")): TextSelector(),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
