# LightPlan for Home Assistant

Draw your rooms, place the lamps, and see the light in 3D, with the real state of your lights in the plan. This repository holds the finished app; it is built elsewhere.

## Install

1. Open **Marketplace** (HACS in older versions), menu, **Custom repositories**. Connect GitHub if it asks.
2. Add this repository's address with type **Integration**, then download LightPlan and restart Home Assistant.
3. **Settings**, **Devices & services**, **Add integration**, **LightPlan**. It appears in the sidebar.

## Use

- **Link lamps** (in the Lighting tab, or select a lamp): choose which light each lamp in the plan is. Several lamps may share one light.
- **Live** shows the lights as they are now, with the current daylight.
- **Try out** changes only the plan. **Apply to house** lists the differences and sends them. It can also save the plan's light as a Home Assistant scene.
- **Control** changes the real lights straight away.
- **Daylight** has two settings: follow the current daylight, and use the Home Assistant location. They work in every mode. Your location is never saved in a plan.
- With Adaptive Lighting, a lamp you change here is marked as manually controlled, so it is not changed back. **Give back** ends that.

Everyone who can sign in to this Home Assistant can open and change the designs. They are in `.storage/lightplan.db`, are part of backups, and stay when you remove the integration. Nothing is sent anywhere else.

## Credits

Models: Khronos glTF Sample Assets, resized and compressed. Velvet sofa: Wayfair, CC BY 4.0 (Khronos glTF samples). Upholstered chair: Wayfair, CC0 (Khronos glTF samples). Leather & wood sofa: Khronos glTF samples, CC BY 4.0. Damask armchair: Wayfair, CC BY 4.0 (Khronos glTF samples). Silk pouf: Wayfair, CC BY 4.0 (Khronos glTF samples). House plant: Khronos glTF samples, CC BY 4.0 / CC0. Vase with flowers: Khronos glTF samples, CC0.
Textures: ambientCG (CC0). Libraries: three.js, three-mesh-bvh (MIT).
