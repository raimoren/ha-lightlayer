# Matter switch library

Settings → Device Library → Switches → Manage switch recipes → Matter lists locally discovered Home Assistant Matter
event entities and offline model references. The integration uses Home Assistant's
existing event entities and their advertised event_types, not the Matter server
WebSocket. Bridged Matter devices may also be listed; these are not necessarily
native Matter-over-Thread radios.

For the IKEA BILRESA E2490 scroll wheel, the community device reference describes
firmwares 1.8.7 and 1.9.15 and nine distinct native GenericSwitch endpoints. Exact
model/vendor, firmware, registry endpoint identity and event-type consistency
are required to suggest controls. Rename-safe endpoint matching uses HA's
documented-in-source registry unique ID construction; other ID formats fall back
to learning. All suggested bindings are explicit draft changes followed by Save
light. Confirm with real hardware. A wheel uses native rotation batches (HA
exposes at most eight counts per event); fast turns may not be fully delivered.

For the E2489 dual button and multi-button Aqara devices the physical order
is not inferred from entity names or count. Learn the desired control. For
documented single-button devices, one supported native event entity may be
suggested; firmware and real gestures still need validation. Unknown devices
can use role-based learning regardless of model. A dedicated initial-press-only
role is distinct from multi-press roles to avoid counting the same press twice.
Latching events are listed, not interpreted as toggles. Existing native mappings
are never changed automatically by this catalog. It is not a set of fully
verified recipes, nor is it a firmware-tracking recipe store.

References:
- [Home Assistant Matter event implementation](https://github.com/home-assistant/core/blob/dev/homeassistant/components/matter/event.py)
- [Home Assistant Matter entity identity construction](https://github.com/home-assistant/core/blob/dev/homeassistant/components/matter/helpers.py)
- [BILRESA device reference](https://github.com/Vituhlos/ha-ikea-bilresa/blob/main/docs/DEVICE_REFERENCE.md)
- [TUO Smart Button community events](https://community.home-assistant.io/t/are-stateless-matter-thread-buttons-supported-tuo-button-only-shows-battery-state/595422?page=2)
- [Aqara W100 Matter observations](https://forum.aqara.com/t/w100-as-matter-with-m3-hub-in-homey-homekit-and-ha/151497)
- [Aqara H1 event observations](https://community.home-assistant.io/t/triggering-automation-when-state-doesnt-change-aqara-wireless-switch-on-matter/766449)
- [Aqara T1/H1 controller blueprint](https://community.home-assistant.io/t/configure-aqara-smart-controllers-in-an-automation/986147)

References provide model-level evidence, not LightLayer hardware certification.
