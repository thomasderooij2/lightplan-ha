"""Set up LightPlan with one click; there is nothing to fill in."""

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

DOMAIN = "lightplan"


class LightPlanConfigFlow(ConfigFlow, domain=DOMAIN):
    """One confirmation step."""

    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        """Ask to confirm."""
        if user_input is not None:
            return self.async_create_entry(title="LightPlan", data={})
        return self.async_show_form(step_id="user")
