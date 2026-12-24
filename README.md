# Sample mods for Kit Mystery Challenge: Demystified

Three packages for the fan-made PC port of *Kit Mystery Challenge!*, and the tools to make your own: an add-on for Blender and the scripts that made the samples. You need the port and your own copy of the game.

| ![The robot of Meme Plaza](images/meme_plaza.png) | ![The lilac letter](lilac/ui/letter.png) |
|---|---|

| Package | What it does | What it shows |
|---|---|---|
| [detective_kit](detective_kit/README.md) | Kit wears a trench coat and a hat | A new model with its texture and animations |
| [meme_plaza](meme_plaza/README.md) | A new place, full of people who have caught a joke, with a robot of its own | Cameras, traps, characters, items, scripts |
| [lilac](lilac/README.md) | A small mystery, "The Lilac Letter" | Evidence, clue book, an accusation and an ending. No models, only texts, scripts and pictures. |

## Play them

1. Copy the folders `detective_kit`, `meme_plaza` and `lilac` into the folder `mods` beside `kit-mystery.exe`.
2. Start the game and choose **Mods** in the main menu.
3. Switch on what you like and choose **Apply**.

Meme Plaza is then under **Free Play**, and The Lilac Letter under **Play**, **User Mysteries**.

If you build the port yourself, put this repository beside its folder under the name `mods`. The build then copies the packages, and `zig build check` and `zig build play` test them, too.

## Make your own

The guides are in the folder `docs` of the port's repository. Start with `modding-guide.md`. The quickest way is to copy one of the packages here, give it a new `id` in `mod.xml`, and change it.

For models you also need Blender 5.1 or later and the [Webfoot DS add-on](tools/INSTALL_BLENDER_ADDON.md). It reads and writes the models and textures of the game.

| Folder | Contents |
|---|---|
| `tools` | The add-on, and the script that packs it for Blender |
| `tools/samples` | The scripts that made the models of Detective Kit and Meme Plaza |
| `source` in each package | Its Blender files or drawings. The game does not need them. |

To look for mistakes in a package:

```
kit-mystery --check --mod PATH\TO\PACKAGE
```

## Licence

Everything here is released under the GNU GPL v3 or later, see [LICENSE](LICENSE). What you build from it has to stay under that licence.

The packages contain no files of the original game. They call its people and places by name, and these come from the player's own copy. Please keep it that way in packages that you share.

This is a fan-made project and is in no way affiliated or associated with the original owners. Like the port, it was made with AI coding assistance; what its maintainer says about that is in the README of the port.
