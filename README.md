# SpaceMouse for LichtFeld Studio

Navigate the main viewport with a 3Dconnexion cap. This Windows x64 plugin uses
the installed 3DxWare driver directly. It does not simulate mouse drags, modify
training cameras, or change the lens. Enterprise navigation was verified with
LichtFeld Studio v0.5.5-dev-117-gdb1fa62f2. Other models exposing the same
TDxInput interface are not hardware-tested.

## Install

Install the Windows 3DxWare driver and verify that its device settings recognize
the cap. For a manual install, download the **win64 ZIP** from
[Releases](https://github.com/tomhalpin8/LichtFeld-SpaceMouse-Plugin/releases).
With LichtFeld closed, extract the distribution ZIP into
`%USERPROFILE%\.lichtfeld\plugins`. The manifest should end up at
`plugins\spacemouse\pyproject.toml`. In LichtFeld's Plugin Manager load
**SpaceMouse** (shown as `spacemouse` in some host versions) and select **Load on Startup** if desired. As for
other plugins, the host must have a working bundled Python and uv.

## Navigate

**No device selection is needed in Preferences > Gamepad.** That picker is
separate from the plugin. Confirm the cap works in 3Dconnexion Settings, load
the plugin, open its SpaceMouse tab and focus the viewport. Click **Reconnect
SpaceMouse** after plugging in a device or restarting 3DxWare. If the panel
shows a driver error, include its full status, your OS, driver version and
SpaceMouse model when reporting it. A working driver sensor can navigate even
when 3DxWare does not identify the model. Linux and macOS are not supported.

Focus LichtFeld and open the **SpaceMouse** tab. **Connected** means the
driver has acquired the device. Navigation also works with another tab selected.

- **Orbit** turns the scene around the current viewport pivot. Push or pull
  to dolly; move the cap laterally to pan. Use LichtFeld's normal framing
  controls to establish a pivot near the subject first.
- **Fly** turns the camera in place and translates relative to its orientation.
- The camera follows the cap directly. Center the cap to stop.
- **Lock roll (keep upright)** levels a tilted camera when enabled, ignores cap
  roll and keeps yaw and pitch level with the project's navigation vertical.
  It works in Orbit and Fly, and stops pitch just short of straight up or down
  so the horizon never flips. Leave it unchecked for free six-axis navigation.
- Use movement and rotation speeds independently. Raise **Dead zone** if the
  view creeps with the cap released. Leave **Axis input** on **Simultaneous
  (6 axes)** to pan and rotate together. **Single
  dominant axis** is an optional precision mode that deliberately ignores the
  other five axes. Translation and rotation can each be locked independently.
- **Axis directions** reverses individual axes. Changes persist per Windows user.
- Switching to another app releases the driver. Returning to LichtFeld
  reacquires it. Unplugging the device or restarting 3DxWare triggers retries.

The plugin controls the main viewport only, not a scene object's transform.
Custom Enterprise keys and LCD layouts are not implemented. Avoid binding the
cap to emulated mouse movement in 3DxWare while using native navigation.
**Waiting for 3DxWare** means the native interface could not be acquired;
check the driver, USB connection and Windows architecture.

## Development

The native bridge is built against the type library registered by the installed
3DxWare driver. No vendor DLL is redistributed. A Windows x64 build of the
bridge is included so users do not need a compiler. To rebuild it with Visual
Studio 2022 C++ tools and CMake, from the repository root:

```powershell
cmake -S native -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
Copy-Item build/Release/spacemouse_bridge.dll .
python -B -m unittest discover -s tests -v
```
