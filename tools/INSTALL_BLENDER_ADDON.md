# Webfoot DS add-on for Blender

The add-on imports and exports the game's models (`.dss`) and textures
(`.dstex`). It was tested with Blender 5.1.2 on Windows. It does not install in
versions before 5.1.

## Install

1. Build the zip with Python 3, in the folder of this repository:
   `python tools/build_blender_addon.py`. It is written to
   `output/webfoot_ds_tools-2.0.0.zip`.
2. In Blender, open Edit > Preferences > Add-ons, choose Install from Disk in the
   menu at the top right, and select the zip. You can also drop the zip on the
   Blender window.
3. Optional: in the add-on's preferences, set Unpacked Archive to the folder with
   the unpacked files of your copy of the game. `kit-extract` of the port makes
   one, with `--gamedata`. It is only needed for models that are not in the same
   folder as their textures.

Remove version 1 of the add-on first if you have it.

## Import

File > Import > Webfoot DS Model (.dss), or drop a `.dss` file on the viewport.
"Import As" has three modes:

| Mode | Use |
|---|---|
| Separate Models | Each file becomes a collection |
| One Character | Select all files of one `Actors` folder. The first gives the mesh and skeleton, and every file becomes an action |
| Animations Only | Adds each file as an action to the active armature, by bone name. Turn on Keep Bone Lengths if the character has other proportions |

"Game Shading" looks like the DS: one light from the view direction, no texture
filter. "Principled BSDF" needs lights in the scene. The choice has no effect on
the export.

## Export

File > Export > Webfoot DS Model (.dss) writes the active collection, the
selection or the scene. The textures go next to the model. Textures that you did
not edit are written unchanged.

Units are metres, Z is up, and characters face +Y. The file always has 30 frames
per second; other scene rates are converted.

### Characters

1. Import an existing character as One Character to get a skeleton, a sense of
   scale and its animations. You can also use an armature of your own.
2. Give the mesh vertex groups that are named like the bones, and an Armature
   modifier. Turn off Deform for control bones; they are not exported.
3. Make one action for each animation, named like the file: `walter_stand`,
   `walter_walk` and so on.
4. Export with Animation set to All Actions. This writes one file per action.

Export all animations of a character together. The game shares one mesh between
these files, so they need the same mesh and the same bones in the same order.

### Areas

What an object becomes depends on its type and name:

| Object | Result |
|---|---|
| Mesh | Visible, and solid for collision and stylus |
| Mesh with `?` in front of its name | Not drawn, but still solid: collision box |
| Mesh with `-` in front of its name | Drawn, but not solid |
| Mesh `Trap_...` | Trigger. It needs an entry in the area's Lua table `Traps` |
| Mesh `Item_...` | Item that the player can pick up, with callbacks in the area's Lua script |
| Empty | Helper, such as an entry point |
| Camera `Camera_Default` | First view and the lens of the area |
| Curve (one Bezier or poly spline) | Path |

The Webfoot DS panel in the object properties sets the `?` and `-` marks and
billboards. The marks also apply to the children of an object.

A mesh with a colour attribute, a UV map and a texture is drawn with these colours
in place of the light. Use this for baked lighting; most areas of the game do. A
material of one plain colour ignores them, and turns black where it looks away
from the camera. Give it a small picture of that colour instead.

### Materials and textures

A normal material with an image texture or a base colour works as it is. The
Webfoot DS panel in the material properties has the DS lighting colours and
animated textures.

- Images are scaled to powers of two, up to 256 pixels by default.
- "DSTEX Format" is chosen from the number of colours and the transparency.
- The game loads a texture by its name from the model's own folder, so names must
  be unique in that folder.

## Limits

- **Position steps.** A mesh stores positions in 1023 steps across its size. A
  20 m floor has steps of 2 cm, so split large meshes where parts must meet.
- **Animation length:** 255 frames (8.5 seconds).
- **Triangles.** The DS can draw 2048 triangles per frame. Shipped characters
  have about 400.
- **Back faces** are never drawn. Model both sides where both can be seen.
- **Vertex normals of skinned meshes** are calculated by the game. Custom normals
  and sharp edges have no effect there.
- **Shear** cannot be shown in Blender. No shipped file has it; the importer warns
  about it.

## Get a model into the game

The port takes models from packages, without changing the files of the game. The
guides in the folder `docs` of its repository go step by step from an empty scene
to the finished package:

- `making-characters.md`: people, outfits, a new Kit
- `making-areas.md`: places with traps and cameras
- `modding-guide.md`: the package around them

Two finished examples with their `.blend` files are
[detective_kit](../detective_kit/README.md) and
[meme_plaza](../meme_plaza/README.md). Export them again as they are, and you get
exactly the files that are in the packages.

The original game for the DS cannot take new models. The files would have to go
back into its archive, `FileSystem.pak`, and there is no tool for this step.

## Command line

Without installing, convert models to `.blend` files:

```bash
blender --background --python tools/blender_import_webfoot.py -- \
    --model PATH/TO/gamedata/Actors/walter/walter_stand.dss --output output
blender --background --python tools/blender_import_webfoot.py -- \
    --all PATH/TO/gamedata/areas --output output
```

An existing `.blend` file with the same name is replaced.
