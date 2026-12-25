"""LightPlan: plan the lights in your home and see the real ones in it.

This side only serves the app, puts it in the sidebar and stores designs. The app itself reads and
controls lights through the Home Assistant frontend, as the person who is signed in.
"""

import json
import logging
from pathlib import Path
from urllib.parse import quote, unquote

from aiohttp import web

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .designs import Designs, Refused

DOMAIN = "lightplan"
PANEL = "lightplan"
MAX_PLAN = 8_000_000
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Open the designs and add the page to the sidebar."""
    version = str((await async_get_integration(hass, DOMAIN)).version)
    designs = Designs(hass.config.path(".storage", "lightplan.db"))
    await hass.async_add_executor_job(designs.open)
    url = f"/lightplan_app/{version}"
    if DOMAIN not in hass.data:  # paths and views stay for as long as Home Assistant runs
        hass.data[DOMAIN] = {}
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url, str(Path(__file__).parent / "app"), True)]
        )
        hass.http.register_view(DesignsView())
    hass.data[DOMAIN]["designs"] = designs
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name="lightplan-panel",
        sidebar_title="LightPlan",
        sidebar_icon="mdi:floor-plan",
        module_url=f"{url}/panel.js",
        config={"app": f"{url}/index.html"},
        require_admin=False,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Take the page out of the sidebar. The designs stay."""
    frontend.async_remove_panel(hass, PANEL)
    if designs := hass.data[DOMAIN].pop("designs", None):
        await hass.async_add_executor_job(designs.close)
    return True


class DesignsView(HomeAssistantView):
    """Designs over HTTP, only for people signed in to Home Assistant. Same calls as worker/index.js."""

    url = "/api/lightplan/{path:.+}"
    name = "api:lightplan"
    requires_auth = True

    async def get(self, request: web.Request, path: str) -> web.Response:
        return await self.handle(request, path)

    async def post(self, request: web.Request, path: str) -> web.Response:
        return await self.handle(request, path)

    async def put(self, request: web.Request, path: str) -> web.Response:
        return await self.handle(request, path)

    async def patch(self, request: web.Request, path: str) -> web.Response:
        return await self.handle(request, path)

    async def delete(self, request: web.Request, path: str) -> web.Response:
        return await self.handle(request, path)

    async def handle(self, request: web.Request, path: str) -> web.Response:
        """Run one call and turn a refusal into the message the app shows."""
        hass: HomeAssistant = request.app["hass"]
        try:
            designs: Designs | None = hass.data[DOMAIN].get("designs")
            if designs is None:
                raise Refused(503, "server", "LightPlan is not running in Home Assistant.")
            return await self.route(hass, designs, request, path.split("/"))
        except Refused as err:
            return self.json({"error": err.code, "message": str(err), **err.extra}, err.status)
        except web.HTTPRequestEntityTooLarge:
            return self.json(
                {"error": "big", "message": "Home Assistant accepts at most 16 MB. Use a smaller 3D model."}, 413
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("LightPlan could not handle %s %s", request.method, path)
            return self.json({"error": "server", "message": "Home Assistant could not do that. See its log."}, 500)

    async def route(self, hass, designs: Designs, request: web.Request, parts: list[str]) -> web.Response:
        """Find the call and run it outside the event loop."""

        async def run(call, *args):
            return await hass.async_add_executor_job(call, *args)

        match (request.method, *parts):
            case ("GET", "plans"):
                return self.json(await run(designs.list))
            case ("POST", "plans"):
                meta, body = await self.plan(request)
                return self.json(await run(designs.add, meta, body))
            case ("GET", "plans", plan):
                name, rev, body = await run(designs.read, plan)
                return web.Response(
                    body=body,
                    content_type="application/octet-stream",
                    headers={"x-rev": str(rev), "x-name": quote(name), "cache-control": "no-store"},
                )
            case ("PUT", "plans", plan):
                meta, body = await self.plan(request)
                return self.json(await run(designs.save, plan, meta, body))
            case ("PATCH", "plans", plan):
                try:
                    name = str((await request.json())["name"])
                except (ValueError, KeyError, TypeError) as err:
                    raise Refused(400, "bad", "That request was not understood.") from err
                return self.json(await run(designs.rename, plan, clean(name)))
            case ("DELETE", "plans", plan):
                return self.json(await run(designs.remove, plan))
            case ("POST", "plans", plan, "copy"):
                return self.json(await run(designs.copy, plan))
            case ("GET", "plans", plan, "versions"):
                return self.json(await run(designs.versions, plan))
            case ("POST", "plans", plan, "versions", number) if number.isdecimal():
                return self.json(await run(designs.restore, plan, int(number)))
            case ("PUT", "models", sha):
                return self.json(await run(designs.put_model, sha, await request.read()))
            case ("GET", "models", sha):
                return web.Response(body=await run(designs.get_model, sha), content_type="application/octet-stream")
        raise Refused(404, "none", "Not found.")

    async def plan(self, request: web.Request) -> tuple[dict, bytes]:
        """Read and check a design and what is said about it."""
        body = await request.read()
        try:
            meta = json.loads(unquote(request.headers["x-plan"]))
            refs = [str(ref) for ref in meta["refs"]][:200]
            out = {
                "name": clean(str(meta.get("name") or "")),
                "v": int(meta["v"]),
                "refs": sorted(set(refs)),
                "base": meta.get("base"),
                "force": meta.get("force") is True,
                "stamp": str(meta.get("stamp") or "")[:40] or None,
                "sent": [str(s) for s in meta.get("sent") or []][-20:],
            }
        except (ValueError, KeyError, TypeError) as err:
            raise Refused(400, "bad", "That request was not understood.") from err
        if body[:2] != b"\x1f\x8b":
            raise Refused(400, "bad", "That request was not understood.")
        if len(body) > MAX_PLAN:
            raise Refused(413, "big", "This plan is too big to store.")
        return out, body


def clean(name: str) -> str:
    """Return a usable name."""
    return name.strip()[:200] or "My home"
