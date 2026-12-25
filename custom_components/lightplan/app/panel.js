// The page in Home Assistant's sidebar. The app runs in a frame of its own, so styles and keys never mix,
// and gets Home Assistant's connection through `frame.lightplan` (see src/core/house.js).
class LightPlanPanel extends HTMLElement {
  set hass(h) { this.host.hass = h; this.host.changed?.(); }
  set narrow(v) { this.host.narrow = v; this.host.shape?.(); }
  set panel(p) { if (this.frame || !p) return; this.frame = Object.assign(document.createElement('iframe'), { title: 'LightPlan', allow: 'fullscreen; clipboard-write' }); this.frame.style.cssText = 'display:block;border:0;width:100%;height:100%;background:#1f1f1f'; this.frame.lightplan = this.host; this.frame.src = p.config.app; if (this.isConnected) this.append(this.frame); }
  constructor() { super(); this.host = { hass: null, narrow: false, menu: () => this.dispatchEvent(new Event('hass-toggle-menu', { bubbles: true, composed: true })) }; }
  connectedCallback() { this.style.cssText = 'display:block;overflow:hidden;height:calc(100vh - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px))'; if (CSS.supports('height:100dvh')) this.style.height = 'calc(100dvh - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px))'; if (this.frame && !this.frame.isConnected) this.append(this.frame); }
}
if (!customElements.get('lightplan-panel')) customElements.define('lightplan-panel', LightPlanPanel);
