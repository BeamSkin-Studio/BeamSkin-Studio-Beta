# BeamSkin Studio

## Installation

1. **Download BeamSkin Studio**
- Download zip from release


2. **Extract ZIP**
- extract it to were u want to have BeamSkin Studio


3. **Run the Install.bat file**
- It will install everything that is required to run BeamSkin Studio


4. **After everything is installed**
- after the install is done it will launch BeamSkin Studio, but use the BeamSkin Studio.bat to launch the program afterward for a quicker launch




## Features
- Automatic update checking (checks GitHub for new versions on startup)
- Current version is pulled from `version.txt`
- The Skin Maker, a built-in image editor with a live 3D view and workspaces like Photoshop, GIMP and Paint.NET. It opens and saves .psd, .psb, .xcf and .pdn files, and takes brushes, patterns, gradients, swatches and layer styles made for these programs. The How to Use tab explains it
- Custom skin layers can target vehicle windows; use a DDS matching the vehicle's glass UVs and an opacity map. The generated window material is tied to the paint skin, so selecting that skin applies both.

To add window artwork, open the **WINDOWS** tab in the Generator's custom layers section, add a layer, and provide a glass-UV DDS texture plus an opacity map. **BODY** and **WINDOWS** layers are saved with and applied alongside the same paint skin, but each uses its own material-stage limit. Window UV layouts vary by vehicle. BeamSkin Studio resolves materials and glass meshes from the vehicle's DAE bindings and searches the game install, the mod location registered for that vehicle, and matching ZIP or unpacked mods in BeamNG's mods folder. Mods need to keep BeamNG's standard `vehicles/<vehicle-id>/...` layout. Game and mod source files are read-only.

In **WINDOWS**, first select a mesh from the selector above the layer cards, then add or edit that mesh's own layer stack. Each mesh has its own available material-stage capacity; layers for another mesh do not consume it. **All window materials** remains available for older projects and layers intended to affect every window. The generated skin mod includes a DAE override for individually targeted meshes, rebinding only those nodes to cloned glass materials, plus the skin-specific material stages. The BeamNG installation is not edited. Because the mod overrides the vehicle's DAE file, it can conflict with another mod that replaces that same model.

Vehicles without a compatible glass material/DAE binding, or whose source material has no free paint stage, cannot use this option. Export reports an error rather than silently omitting the artwork.




## Troubleshooting

**Antivirus / Windows Defender Warnings:** Virus scanners may give false positive warnings, including Windows Defender, Windows SmartScreen, and other antivirus software. This is common with Python applications. The application is safe to use. If you encounter warnings, click "More info" and "Run anyway" on SmartScreen, or add an exception in your antivirus software.

If you get a `ModuleNotFoundError`, make sure everything was installed correctly,

if u get errors, go to Settings > Report a problem, press Create report and send the file on Discord or github > issues, and tell me how I can replicate it


## Credits

Photoshop, GIMP and Paint.NET are trademarks of their owners. BeamSkin Studio is not affiliated with them, and none of their files are included.
