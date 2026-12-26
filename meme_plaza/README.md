# Meme Plaza

A flat square where everybody has caught a joke that has not been invented yet. It shows what a place in a package can have, and its scripts have comments for reading along.

| File | Contents |
|---|---|
| `mod.xml` | The place, its map picture and song, and the variables that are saved |
| `game/areas/meme_plaza/` | The model of the place and its textures |
| `game/actors/meme_plaza_bot/`, `game/actors/Meme_Plaza_Bot.lua` | A robot with four animations and a blinking face |
| `game/Scripts/Scripts_Meme_Plaza.lua` | What happens there |
| `game/Dialogs/English/Dialogs_Meme_Plaza.lua` | What is said there |
| `addons/Scripts/Scripts_FrontYard.lua` | Puts the robot into the front yard. He shows the way. He stays out of the mysteries of other packages. |
| `addons/Scripts/Scripts_Inventory.lua` | Names of the two items for the evidence screen |
| `ui/texts.xml`, `ui/plaza.png` | Better names for things, a text that names the right button, the picture for the map |
| `source/meme_plaza.blend`, `source/memebot.blend` | Place and robot for Blender 5.1 or later. The game does not read them, and the build does not copy them. |

On the plates in the floor stands how each trap works:

| Plate | Kind |
|---|---|
| Exit, See my house | `NonContinuous`: each time that Kit steps on it |
| Stirling's plan | `Once` |
| Pay respects | `Activate`: with the button |
| Open the gate | `ActivateOnce` |
| Egg counter | `Continuous`: as long as she stands on it |

One more trap has no plate. It is in a corner.

The guides that go with it are in the folder `docs` in the repository of the port: `making-areas.md`, `making-characters.md`, `lua-scripting.md` and `modding-guide.md`.

Models and textures were made by a script, `samples/meme_plaza.py` in the repository of the tools. Running it again overwrites the Blender files, the models and `ui/plaza.png`, but not the scripts.

Licence: none needed, it is in the public domain ([CC0 1.0](../LICENSE)). Aunt Millie, Roger, Ruthie and the others are called by name and come from the player's own copy of the game. No file of the game is in this package.
