from __future__ import annotations

from typing import TypedDict, Literal


EntryType = Literal["title", "subtitle", "item", "note", "separator"]

class Entry(TypedDict):
    type:  EntryType
    text:  str


def title(text: str) -> Entry:
    return {"type": "title", "text": text}

def subtitle(text: str) -> Entry:
    return {"type": "subtitle", "text": text}

def item(text: str) -> Entry:
    return {"type": "item", "text": text}

def note(text: str) -> Entry:
    return {"type": "note", "text": text}

def separator() -> Entry:
    return {"type": "separator", "text": ""}


CHANGELOGS = [

    {
        "version": "1.1.0.Stable",
        "date": "01-01-2027",
        "entries": [
            title("🚀 New Features"),
            subtitle("Plugins in the Skin Maker"),
            item("Plugins made for Paint.NET and Photoshop now work on Linux, too. They need Wine, or Proton from Steam. The Skin Maker finds it by itself"),
            item("Paint.NET: effects that run on the graphics card work now, on Windows and Linux. C# scripts of CodeLab and plugins for more file types work as well, for example AVIF"),
            item("Photoshop: scripts (.jsx, .js, .psjs), actions (.atn) and panels (.ccx, .zxp) run inside the Skin Maker, without Photoshop"),
            item("GIMP: scripts (.scm, .py) run without GIMP. Plug-ins that are programs work, too, if GIMP 3 or 2.10 is on your computer"),
            subtitle("Smart Objects"),
            item("Smart objects of Photoshop files stay smart objects: open their contents, change them, and the layer follows. They keep their size, rotation and bends, and are saved in .psd files again\nTurn any layer into a smart object, to make it smaller and larger again without losing quality"),
            subtitle("3D Model for Substance Painter"),
            item("The UV Exporter saves a vehicle as a 3D model (.dae) with the UV map of the skin, ready to paint on in Substance Painter. How to Use explains every step"),
            subtitle("One File for Linux"),
            item("BeamSkin Studio comes as an AppImage for Linux now: one file with everything in it, nothing to install. Allow it to run and double-click it\nIt updates itself, like the .exe on Windows. The ZIP with the installer is still there"),
            subtitle("Signed Updates"),
            item("BeamSkin Studio only installs updates that were signed by its maker. An update from anyone else, or a file that was changed on the way, is refused\nIf an update goes wrong, the version you had is put back"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Messages"),
            item("Messages have a new look that matches the rest of the program. What happened stands out, what to do about it is below, and a bar shows how long the message stays. It waits while your mouse is over it"),
            item("When your mod is done, the progress bar itself tells you, and it says why if something went wrong. You see it on every page now, not only on the Project page"),
            subtitle("Skin Maker"),
            item("Use in project replaces Save to mod\nIt puts your texture straight into a skin on the Project page, in the right field: the DDS texture, or the base color map and palette map of a colorable skin. Generate Mod then makes the mod, with everything else you set up there\nClick it again after a change, and the same skin gets the new picture"),
            item("Opens more kinds of pictures, for example .gif, .tif, .avif, .jp2 and .qoi\nLarge GIMP files open faster"),
            item("SVG files can still be opened and added as layers, but a skin is no longer saved as SVG"),
            subtitle("Add Vehicles"),
            item("Import from Mod is much better at telling what a mod is: a vehicle of its own, or an add-on for another one. It goes by the same rule as the game, not by names\nAdd-ons are no longer offered as a new vehicle. The card says which vehicle they are for and what they bring: a body, parts, skins or configurations"),
            item("An add-on body is only offered when the skins of its vehicle don't fit it\nIf its vehicle is missing, or a download is incomplete, the card says so"),
            subtitle("Problem Reports"),
            item("Report a problem can include one of your saved projects, not only the open one. You pick it from the same list as when you load a project\nThe project always comes with its skin files and its finished mod now, so the report shows whether a file or the program causes the problem. Skins larger than 4K are scaled down, and a report that is too large for Discord can be made smaller with one click\nMore personal details are taken out: your name everywhere, license plates, hidden details in pictures, and names and folders in the picture of the window. The author, mod and skin names you chose stay"),
            item("Help when BeamSkin Studio doesn't start. If it crashes, hangs or stops with an error while it starts, a window opens by itself: you can try again, or create a report that shows what went wrong\nWorks with every download: .exe, AppImage and ZIP, on Windows and Linux"),
            subtitle("Linux"),
            item("The Skin Maker is almost as fast on Linux as on Windows now"),
            subtitle("Source Code"),
            item("The source code of every program that comes with BeamSkin Studio is on GitHub, in the folder \"native\""),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Skin Maker"),
            item("SVG files with clip paths, masks, blend modes or shadows look right now, at every size. Before, parts that should be cut off were shown, or some were missing on large skins"),
            item("Paint.NET plugins that move or align things, for example Align Object, no longer lose parts of the picture or show them twice"),
            item("Plugins for Paint.NET could fail now and then for no reason\nFixed a crash and a freeze on Linux"),
            subtitle("3D Preview"),
            item("Shows the configurations and parts of the game's own vehicles no matter where BeamNG.drive is installed, for example from Epic Games or in a folder of your own. Before, it only looked in Steam's folders"),
            item("Opening a vehicle without a 3D model no longer shows \"Something went wrong inside BeamSkin Studio\""),
            item("Mesh grilles at the front of some cars are see-through now. Before, they were white or grey panels"),
            item("Cars that use textures of another car look right now, mostly modded ones. Before, their paint could look matte, and seats or windows could be plain white"),
            item("The thin light lines along door gaps and other edges are gone, mostly on modded cars. The gaps are dark now, like in the game"),
            item("Mods that only come with a model in an older BeamNG format open in the 3D preview now. Before, you only got an error"),
            item("Fixed a modded car that was loaded and drawn twice, which made it slow to open. Other mods with an older model file open faster, too"),
            subtitle("Add Vehicles"),
            item("The page stays where it is when you delete a vehicle. Before, it jumped to the bottom"),
            subtitle("Problem Reports"),
            item("Reports made with the .exe now say where it crashed or stopped responding. Before, that part was missing"),
            subtitle("Skins"),
            item("Skins for the newer Ibishu Pessima no longer paint over its grille, badge and window frames. Generate your mod again to fix a skin you already made"),
            separator(),
            title("📝 Notes"),
            note("Scripts, panels and plug-ins are programs that other people made. The Skin Maker asks before one runs for the first time. Only allow those from places you trust."),
            note("Encrypted Photoshop scripts (JSXBIN) and Adobe's online AI don't work."),
            note("The downloads are called BeamSkin-Studio now, without \"Beta\"."),
        ]
    },


    {
        "version": "1.0.0.Stable",
        "date": "31-12-2026",
        "entries": [
            title("🎉 The First Full Release"),
            item("BeamSkin Studio is out of beta\nBefore this release, every vehicle and body in the list was tested in BeamNG.drive itself with every kind of skin: pictures, colorable skins, extra layers, window artwork and glowing skins"),
            note("Take a look at the new 1.0 trailer: https://youtu.be/Cc5ZFuUw7ds"),
            separator(),
            title("🚀 New Features"),
            subtitle("Plugins in the Skin Maker"),
            item("Effects made for Paint.NET (.dll) and Photoshop (.8bf) now work inside the Skin Maker, without those programs. Windows only\nTake over the plugins of your own Paint.NET with one click\nIf a plugin crashes or hangs, your skin stays as it was\nEffects that run on the graphics card don't work yet, and the Skin Maker tells you so"),
            subtitle("16 Bits per Channel"),
            item("Skins in the Skin Maker can have 16 bits per channel, for soft gradients without visible steps"),
            subtitle("PNG, DDS and JPG Export"),
            item("The Skin Maker has a new export window with every kind of .dds texture and all options for .png and .jpg files. It suggests what the game needs, and warns when a file would not work as a skin\nThe Skin Maker opens all of these .dds files, too"),
            item("Choose how carefully textures are compressed: Fast, Medium or Slow. Save to mod uses Medium now, so small sharp details keep their right colors"),
            subtitle("Names That Always Work"),
            item("Mod and skin names that would keep a skin from loading in the game are noticed while you type, with the reason. Old projects are checked, too, before the mod is generated\nYou are told when another installed mod already has a skin with the same name for the same vehicle, because only one of them can show up"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Add Vehicles"),
            item("Works out by itself how the skins of a mod are built, and checks the result before the vehicle is added\nVehicles that come without any skins can be added as well: the template is then made from their paint\nIf a mod can't have skins, it says why"),
            subtitle("Skin Maker"),
            item("Much faster with large skins: undo, moving layers and painting are about three times as fast, and a 16K skin is on the vehicle in about a second instead of eight\nProjects open and save two to three times as fast"),
            subtitle("Generating Mods"),
            item("Up to six times as fast on a processor with several cores\nAn existing mod is only replaced when the new one is finished. If something goes wrong, the old one stays"),
            item("Projects are saved the same way: a full disk or a crash can't damage a project you already have"),
            subtitle("Problem Reports"),
            item("Report a problem now looks for the cause itself, for example a wrong folder, a missing texture or a mod that is turned off, and shows it under \"This may be the cause\"\nThe report includes what BeamNG.drive said about your mod"),
            subtitle("Languages"),
            item("The 3D preview and several messages were only in English. They are now in Spanish, Portuguese, Swedish and Chinese, too"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Skins in the Game"),
            item("Skins with the same name on two vehicles or bodies no longer show each other's texture"),
            item("Skins with names in Chinese, Japanese or Cyrillic letters no longer take each other's place\nAn author name with quotes no longer breaks the skin"),
            item("Configurations with \"pc\" inside their name, like \"Popcorn\", opened the plain vehicle"),
            item("A mod name with two dots in a row, or a dot at the end, could keep every mod in the mods folder from loading. With only dots as the name, replacing an unpacked mod could even delete other mods. Such names are refused now"),
            item("Colorable skins with a see-through base map no longer turn black. Soft edges blend with the vehicle's paint"),
            subtitle("Window Artwork"),
            item("Window artwork always shows now. Before, the glass could cover it, by chance, each time a vehicle was spawned\nIt sits in the right place on every body of a vehicle, and lamps are left alone"),
            subtitle("Vehicles"),
            item("The race nose of the Bruckell Moonhawk takes the skin\nSkins on the Gavril Roamer no longer take on the color of the paint\nBox liveries of the game no longer cover your skin on the Gavril H-Series\nSkins for the dump truck, the wheel loader and the European trailers have their own name in the vehicle list"),
            subtitle("Generating Mods"),
            item("When a mod was finished, two messages lay on top of each other. Now there is one"),
            subtitle("Start"),
            item("The message \"Something went wrong inside BeamSkin Studio\" came up at every start, although nothing was wrong"),
            subtitle("Templates"),
            item("If the data folder was kept in the program's folder, every start emptied some skin templates. The program now reads its own templates directly, so they are always complete and up to date"),
            separator(),
            title("📝 Notes"),
            note("Generate your mods again to get the fixes. They only work in newly generated mods."),
            note("If you saved a configuration in the game yourself with a skin whose name has no Latin letters, choose the skin again there after you generated the mod."),
            note("The download is about 40 MB larger than before, because of what the plugins need."),
        ]
    },


    {
        "version": "0.13.1.Beta",
        "date": "27-12-2026",
        "entries": [
            title("🐛 Bug Fixes"),
            subtitle("Old material files now gets updated"),
            item("Old Material files C:\\Users\\<user>\\AppData\\Roaming\\BeamSkinStudio\\vehicles was always used and never updated before, but it has now been fixed, now every new update will trigger new seeding of the vehicle files so that they always stay up to date"),
        ]
    },


    {
        "version": "0.13.0.Beta",
        "date": "26-12-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Skin Maker"),
            item("Paint skins right inside BeamSkin Studio: a full image editor with layers, masks, groups, blend modes, adjustment layers and layer styles\nSee the skin on the vehicle while you paint. Point at the vehicle and the picture shows the same spot\nThe UV template lies over the picture as a guide, and the paint bucket and magic wand stop at the edges of the body panels\nPaint both sides of the vehicle at once, make colorable skins with a paint mask, and work in sizes up to 16K\nSave to mod puts the skin in the game with one click, and can do it again after every change"),
            subtitle("Skin Maker Workspaces"),
            item("Work the way you know: switch between a Photoshop, a GIMP and a Paint.NET workspace, each with its own tools, panels, menus and keyboard shortcuts"),
            subtitle("Photoshop, GIMP and Paint.NET Files"),
            item("The Skin Maker opens and saves .psd, .psb, .xcf and .pdn files with their layers\nEdit the layer in sends one layer to Photoshop, GIMP or Paint.NET on your computer and takes it back every time you save there"),
            subtitle("Brushes and Presets"),
            item("Drop brushes, patterns, gradients, colors, shapes and layer styles made for Photoshop, GIMP or Paint.NET into the Skin Maker, as files, folders or a .zip\nMake your own effects as plugins, starting from an example"),
            subtitle("Glowing Skins"),
            item("Parts of a skin can now give off light in the game, for example neon lines, lava cracks or a logo: turn on Glowing skin and add an emissive map\nCustom layers can glow too, each with its own emissive map and strength\nChoose how strong it glows, if it looks equally bright by day and night, and if it takes the car's paint color\nThe 3D preview shows the glow like the game does"),
            subtitle("See-Through Skins"),
            item("Turn on See-through body and the dark parts of the skin disappear. Only the bright and glowing parts stay, for example for a car made of neon lines\nThe darker a part is, the clearer it gets"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Add Vehicles"),
            item("Drop mods anywhere on the page: .zip files, unpacked folders or a whole folder of mods\nEvery mod shows how far its scan is, and what was found is listed with pictures. If something can't be added, it says why\nScanning is faster and needs far less disk space, because only the needed files are read from the mod\nVehicles, variants and add-on bodies are now together on one page"),
            subtitle("3D Preview"),
            item("Vehicles open 5 to 12 times faster, usually in under a second, and need only about half the memory\nBoth textures of vehicles with a second body, like box trucks and ambulances, are shown together\nNew settings for the renderer, the cache and the memory it may use"),
            subtitle("Start"),
            item("BeamSkin Studio starts about four times faster\nThe first start is a short setup that finds your BeamNG.drive folders for you"),
            subtitle("Window Detection"),
            item("The list of windows is far more accurate: windows that were missed are found, and parts that are not windows are gone"),
            subtitle("Settings, About and Car List"),
            item("Settings are sorted into clear sections, and folders can be opened, pasted or found for you\nThe Car List finds vehicles by name, ID or body in any word order, and can show only the ones you added\nThe About page shows the licenses"),
            subtitle("Error Reports"),
            item("Something went wrong? Report a problem makes one file with everything needed to find the cause, ready to paste into Discord or GitHub. It is in Settings, on the About page and in error messages\nCrashes, freezes and errors are now always written down, so nothing has to be turned on and tried again first"),
            item("The report can include the finished mod of your project, with skins scaled down to 4K. Your own files stay as they are\nIt names the mods your vehicles come from\nIt warns you when the file is over 10 MB, too large for the BeamSkin Studio Discord server without Discord Nitro"),
            item("Settings shows which 3D preview renderer Automatic used last, also after a restart, and the report includes it"),
            subtitle("UV Exporter"),
            item("Templates start in the shape the vehicle's skins have, for example 2:1"),
            subtitle("How To Use"),
            item("New chapters for the Skin Maker, its files and presets, window artwork, glowing skins and see-through skins"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Generating Mods"),
            item("The second texture of trucks and vans with a box, bus or ambulance body now lands on the right parts"),
            item("DDS files saved without a color mark no longer look washed out in the game"),
            item("Configurations added to a skin select the skin in the right slot on every vehicle"),
            subtitle("Window Artwork"),
            item("Artwork no longer floats in the air on bodies that don't have that window"),
            item("Window artwork now also shows on the Bruckell Nine, Hirochi Starlander and Ibishu Miramar"),
            subtitle("Updating"),
            item("Updating from an old version keeps your folders, language and added vehicles"),
            separator(),
            title("📝 Notes"),
            note("Generate your mods again if they have window artwork, or a skin for a vehicle with a box, bus or ambulance body. The fixes only work in newly generated mods."),
        ]
    },


    {
        "version": "0.12.0.Beta",
        "date": "20-12-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Window Artwork"),
            item("Skins can now put artwork on the windows: add a window layer with a DDS texture made for the glass UVs and an opacity map\nApply a layer to all windows, or pick one window mesh so different windows get different artwork\nWindows can also get their own artwork on the inside, with separate inside color and opacity maps"),
            subtitle("Configurations in the 3D Preview and UV Exporter"),
            item("Pick any configuration of a vehicle (vanilla, from your mods, or one you saved in the game) and see it built from exactly that configuration's parts\nSearch the configurations and filter them by Vanilla, Mods or Custom\nThe UV Exporter builds the UV layout from every model file the configuration uses and checks the meshes that take the skin in the game for you\nThe old modes are still there as Legacy (3D preview) and Single model (UV Exporter)"),
            subtitle("Game-Accurate 3D Preview"),
            item("The 3D preview now uses the game's own materials, lighting and tone mapping, so vehicles look much closer to how they look in BeamNG\nChoose between Showroom, Garage and Neutral studio; Garage draws the real garage level around the vehicle\nAuto exposure, with a slider to make the picture brighter or darker\nLicense plates, glass and lights are drawn like in the game"),
            subtitle("3D Preview Showcase"),
            item("Show off your skin with one click from the new Showcase card in the 3D preview\nSnapshot saves the view as it is now, up to 4K\nPhoto set saves 9 photos around the vehicle (front, sides, rear, corners and top), each framed to fill the picture\n360° saves one full turn around the vehicle as a GIF, or as a much smaller full-color WebP\nEverything is saved in Pictures › BeamSkin Studio › Showcase"),
            subtitle("Add-on Bodies from Mods"),
            item("Import from Mod now also finds add-on bodies for vehicles you already have (like a wagon body for the Bastion) and extra paint slots on one vehicle\nSkins made for an add-on body also cover its own panels\nMods that only add configurations are recognized; the 3D preview lists their configurations by itself\nMods that ship only compiled models (no .dae files) can now be shown in the 3D preview"),
            subtitle("One-Click Updates"),
            item("Update & Restart downloads the new version, installs it and restarts BeamSkin Studio by itself\nSee what's included in the update before you install it, and follow the download as it happens\nYour settings and custom vehicles are kept"),
            subtitle("Discord Status"),
            item("While Discord is open, your Discord profile shows that you're using BeamSkin Studio and which vehicle you're making a skin for. Project names are never shown\nIt's on by default; turn it off with Show on Discord in Settings"),
            subtitle("Getting Started"),
            item("New projects show the 4 steps to make a skin mod, ticking each step off as you go\nHide the steps once you know the way"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Skin Form"),
            item("The skin form is split into clear Name, Texture and Optional extras sections\nDrop files straight onto a field, or click it to browse\nThe form shows what's still needed before you can add the skin, and warns about characters the game doesn't allow in skin names"),
            subtitle("3D Preview"),
            item("Vehicles load much faster\nParts are placed the way the game places them, so far fewer parts float or sit in the wrong place (light bar reflectors, beacons, trailer locks, steering shafts, dash switches and more)\nThe sidebar is tidied into Configuration, Skin texture, View and Parts cards"),
            subtitle("Messages"),
            item("Notifications and error messages are clearer: they say what went wrong and what to do about it\nNotifications stack in the corner, show a count instead of repeating, and stay long enough to read\nAll popups share the same look and dim the window behind them"),
            subtitle("How To Use"),
            item("Every chapter is rewritten to match the current app, in every language\nNew chapters for the 3D Preview and the UV Exporter"),
            subtitle("Release Notes"),
            item("The update window shows the release notes of the new version before you install it"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Generating Mods"),
            item("A vehicle whose template is gone no longer makes generating fail without a reason: you're told which vehicle it is and how to fix it"),
            item("Skins for vehicles imported from mods now get the same glossy finish as the built-in vehicles (some came out matte or like chrome)"),
            item("Skins no longer make the unpainted parts glossy: black plastic trim and fender cladding stay matte and chrome stays chrome, like in the game. Material presets now only change the skin itself"),
            subtitle("Custom Vehicles"),
            item("Deleting a custom vehicle or variant now also removes its UV maps and preview pictures"),
            item("Adding a variant no longer replaces the vehicle's own picture in the Car List"),
            subtitle("3D Preview"),
            item("Mirrored parts (like the right side of the Percheron) no longer look dark"),
            item("Light bar reflectors no longer lie on the floor under the vehicle"),
            item("The basic OpenGL renderer (used when your PC can't run the game-accurate one) draws the vehicle again instead of stopping with an error"),
            subtitle("Translations"),
            item("The UV Exporter tab name is now translated"),
            separator(),
            title("📝 Notes"),
            note("Update the BeamSkin Studio exporter mod with the \"Exporter mod setup…\" button. The new version sends more of the game's own part positions to the 3D preview."),
        ]
    },


    {
        "version": "0.10.1.Beta",
        "date": "15-12-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("UV Exporter"),
            item("Made some small improvements"),
            separator(),
            title("Added Cars"),
            subtitle("Hirochi Starlander"),
        ]
    },


    {
        "version": "0.10.0.Beta",
        "date": "25-10-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("3D Model Preview"),
            item("Preview any vehicle in a live 3D viewport before you paint it\nToggle individual body parts, save and load part presets, and see your skin applied to the model\nLoad BeamNG parts to show exactly the parts a spawned vehicle uses, using the new BeamNG exporter mod (install and update it from the new \"Exporter mod setup…\" button)"),
            subtitle("UV Exporter"),
            item("Generate UV paint templates straight from a vehicle's 3D model, now built into BeamSkin Studio\nAuto-select exterior body parts, search and filter mesh groups, and color-code by material or group\nLoad BeamNG parts to select only the exterior parts of your exact vehicle setup"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Expanded UI Refresh"),
            item("The improved UI now covers much more of the app, so dialogs, popups and tools share the same look\nThe exporter mod dialog explains what the mod is, shows its install status and walks you through exporting\nThe exporter mod dialog and its setup buttons are fully translated into every supported language"),
            subtitle("Vehicle Images"),
            item("Updated all vehicle preview images to match the new models from the 0.40 update"),
            separator(),
            title("🚗 New Vehicles!"),
            subtitle("Added Vehicles:"),
            item("Added the Cherrier Percheron truck, with Normal and Box body variants"),
            item("Added the FPU Box Trailer, with 3-Axle Semi and 2-Axle Drawbar variants"),
            separator(),
            title("📝 Notes"),
            note("The 3D preview and UV exporter can read BeamNG's live parts through the BeamSkin Studio exporter mod. You only need it for \"Load BeamNG parts\"; everything else works without it."),
        ]
    },


    {
        "version": "0.9.55.Beta",
        "date": "26-09-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("Remove selected files"),
            item("The selected files can now be easily removed with an X button"),
            subtitle("Adding configs"),
            item("Made a small improvement to the config stuff, it will now check if the paint design in the config file is correct to the skin you are adding it too. if it is incorrect it will make it correct by editing the config file."),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Gavril T Series \"No Texture\" issue"),
            item("Fixed an issue causing Gavril T Series skins to give \"No Texture\""),
        ]
    },


    {
        "version": "0.9.50.Beta",
        "date": "19-09-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Repeating patterns"),
            item("Add repeating patterns via an \"opacity detail map\", \"roughness detail map\", and \"metallic detail map\"."),
            subtitle("Secondary UV toggle"),
            item("Fixes skins applying incorrectly due to `somethingMapUseUV` — toggle off to disable it for that skin."),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Material presets"),
            item("The program now includes 4 material presets:\n1. Car Paint\n2. Glossy Decals\n3. Neon Satin\n4. Matte"),
            subtitle("User interface"),
            item("Improved the UI for a cleaner, more intuitive look."),
            subtitle("Material template files"),
            item("Standardized the material template values across all vehicle material files."),
        ]
    },


    {
        "version": "0.9.25.Beta",
        "date": "13-09-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("EXE Updater"),
            item("The EXE Updater no longer has automated restart after update, this is because it never worked and always gave a python failure. You will need to start the exe manualy after the exe closes itself after updating"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Lansdale skinning"),
            item("Fixed an issue causing lansdale skins to not show at all."),
            subtitle("Mirmar Skinning"),
            item("Fixed an issue causing Mirmar skins to not show correctly."),
            subtitle("Rockbouncer skinning"),
            item("Fixed an issue causing rockbouncer skins to be colorable when they shouldn't."),
            subtitle("Utv skinning"),
            item("Fixed an issue causing utv skins to be colorable when they shouldn't."),
        ]
    },


    {
        "version": "0.9.21.Beta",
        "date": "12-09-2026",
        "entries": [
            title("🐛 Bug Fixes"),
            subtitle("EXE Version - Vehicle template missing - Fixed"),
            item("The EXE issue causing the \"no template for vehicle\" issue has been fixed"),
        ]
    },


    {
        "version": "0.9.2.Beta",
        "date": "12-08-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("Adding modded vehicles"),
            item("the editing logic for the skin material file have been improved, should be better now with less chance of failure"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Vivac skins not showing - Fixed"),
            item("Vivac skins not showing has been fixed, u will have to redo the exports of the mods that has vivac skins.\n\nThe cause was that the .jbeam template file had some icorrect writting."),
            subtitle("Linux file paths being invaled - Fixed"),
            item("the issue that didn't make linux file paths valid should be fixed"),
            separator(),
            title("An EXE Version is now Availble!"),
            separator(),
        ]
    },


    {
        "version": "0.9.1.Beta",
        "date": "10-08-2026",
        "entries": [
            title("🐛 Bug Fixes"),
            subtitle("Generator Tab"),
            item("• Fixed an issue causing the \"edit vehicle info\" to duplicate it's self if you have more then 1 vehicle in the project."),
        ]
    },


    {
        "version": "0.9.0.Beta",
        "date": "09-08-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Retroreflectivity:"),
            item("You can now add real retroreflectivity to your skins!"),
            subtitle("Layers:"),
            item("To make decals look like actual decals, I've made it so everything is done in layers, separating the car paint and decals. This was done because of the new orange peel effect, and because I noticed the cars have a paint-like roughness."),
            subtitle("Edit Vehicle Info:"),
            item("You can now edit the info_skinname.json within BeamSkin Studio, available when adding a config."),
            subtitle("Presets:"),
            item("You can now save material values as a preset that you can easily load and reuse."),
            subtitle("Data Folder:"),
            item("Now everything you add or save is saved at a specific location that you pick, you will need to migrate if you are already using BeamSkin Studio before this update."),
            separator(),
            title("⚙️ Improvements"),
            subtitle("Exporting:"),
            item("Now, during an export, the entire project tab will lock its interactivity until it is finished."),
            subtitle("Export Progress:"),
            item("The export progress bar is no longer at the bottom. It will now appear at the bottom right as a little notification."),
            subtitle("Project Browser:"),
            item("The Remove button now deletes the actual project file."),
            subtitle("How To Use Tab:"),
            item("The guide tab now include images for better understanding."),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Mod Scanner:"),
            item("• Fixed an issue causing \"mod scanner unavailble\"\n• Fixed an issue causing the user to be unable to add the mod after the scan."),
            separator(),
            title("📝 Notes"),
            note("If you are experiencing any issues, then please make a bug report in the discord server!"),
        ]
    },


    {
        "version": "0.8.4.Beta",
        "date": "03-08-2026",
        "entries": [
            title("🐛 Bug Fixes"),
            subtitle("Wentward DT40L"),
            item("Fixed the material file having the wrong normalmap"),
        ]
    },


    {
        "version": "0.8.3.Beta",
        "date": "01-08-2026",
        "entries": [
            title("🏎️ New Vehicles"),
            subtitle("Cherrier Ardente"),
            item("Added Cherrier Ardente."),
            separator(),
            title("Removed Stuff:"),
            subtitle("Discord"),
            item("Removed the Discord Ban popup"),
        ]
    },


    {
        "version": "0.8.2.Beta",
        "date": "31-05-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("Auto add vehicle mod"),
            item("ZIPs: You can now add multiple mods at the same time"),
            subtitle("Mod scanner"),
            item("I have made some improvements on the mod scanner, less chance that it will fail\n\nNOTE:\nPlease remove all your added vehicles and re add them"),
            separator(),
            title("🐛 Bug Fixes"),
            subtitle("Colorable Skin (at position 1) Issue"),
            item("This issue has hopefully been fully fixed now"),
        ]
    },


    {
        "version": "0.8.0.Beta",
        "date": "15-05-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Body variant support"),
            item("You can now do skins for vehicle variants like bus, cargo, box and ambulance"),
            subtitle("Reflective map"),
            item("You can now add reflectivity to your skins, this is useful for police skins and other type of vehicle skins that use reflective decals"),
            subtitle("Unpack toggle"),
            item("You can now export your mod to the unpacked folder as a plain mod folder, no need to extract your mod manually any more"),
            subtitle("Auto add mods"),
            item("BeamSkin Studio can now add you mods for you amd find the correct files, no more finding the correct files manually"),
            separator(),
            title("⚙️ Improvements"),
            subtitle("PySide6 Migration"),
            item("Beamskin Studio now uses PySide6 GUI FrameWork that uses your GPU for the UI rendering, this gives more UI freedom for me the developer and a more stable and smother experience for the users"),
            subtitle("Save and Load Projects"),
            item("I have imporved the save/load feature by giving it a ui window where you can see and select all your saved projects.\n\nnote:\nolder saves done before V.0.8.0.Beta need to be added manually to the load save menu."),
            subtitle("Adding config files is now easier"),
            item("Adding .pc and .jpg files have been improved, now when you press browse on the 2 browse buttons it will open that vehicles folder where your configs are saved for it if the folder exist"),
        ]
    },


    {
        "version": "0.7.20.Beta",
        "date": "18-04-2026",
        "entries": [
            title("⚙️ Improvements"),
            subtitle("PySide6 GUI Framework"),
            item("Switched from customtkinter to PySide6 \n- Expect better and smother experience"),
        ]
    },

    {
        "version": "0.7.0.Beta",
        "date": "10-03-2026",
        "entries": [
            title("🚀 New Features"),
            subtitle("Colorable Skins"),
            item("colorable skins are now supported, allowing you to create skins that can be recolored."),
            subtitle("Online Tab"),
            item("a new online tab has been added, where you can report issues, upload and download skins. It will be availbe when I have a dedicated server up and running."),
            subtitle("Language Selection"),
            item("you can now select your preferred language in the settings. download tab and changelog window has a translator button that uses GoogleTranslator that will hopefully translate to your selected language."),
            item("more languages will be added in future updates."),
            separator(),

            title("🐛 Bug Fixes"),
            subtitle("Citybus Texture Fix"),
            item("Fixed so citybus use the newly named textures"),
            separator(),
        ]
    },


]


def get_changelog_for_version(version: str) -> dict | None:
    version = version.strip()
    for entry in CHANGELOGS:
        if entry.get("version", "").strip() == version:
            return entry
    return None


def get_latest_changelog() -> dict | None:
    return CHANGELOGS[0] if CHANGELOGS else None


def get_all_versions() -> list[str]:
    return [entry["version"] for entry in CHANGELOGS]