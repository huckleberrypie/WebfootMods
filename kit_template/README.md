# Kit Template

An outfit for Kit to start from: a plain figure in a dress, all white. Paint it, reshape it, and it is yours. It appears in Kit's trunk as "White Template".

| | |
|---|---|
| Triangles | 409, as many as the original Kit |
| Height | 1.375 metres when she stands, like Kit. The joints are where Kit has hers, so she fits the doors, chairs and cameras. |
| Movements | All seven: stand, walk, run, turn, walk backwards, sit, skip |
| Texture | One, `kit_template`, 256 × 256 pixels. Every part of the figure has a place of its own on it, left and right too. |
| Skeleton | 17 bones |

## Make your own outfit

1. Copy the folder and give it a name of its own, for example `my_raincoat`.
2. Give the package a new `id` and `name` in `mod.xml`, and the outfit a new `actor` and `name`.
3. Rename `game/actors/Kit_Template.lua` and the folder `game/actors/kit_template` to the new `actor`. Both need the same name.
4. Open `source/kit_template.blend`. Paint the image `kit_template` in the workspace Texture Paint, then choose Image > Pack. The UV Editor shows which part of the picture belongs where.
5. Change the shape if you like. New points need a weight for the bones.
6. Click the collection `Kit_Template` and choose File > Export > Webfoot DS Model (.dss) with **Active Collection** and **All Actions**. Export into your folder in `game/actors`.
7. Start the game, switch the package on under **Mods**, and choose the outfit in the trunk. After another export, press F5.

The movements are actions in the Blender file. To see one, select the skeleton and choose it in Object Properties > Animation. The exported files are named after the actions, and the Lua file lists them.

More about all of this is in `docs/making-characters.md` in the repository of the port. The export needs the Webfoot DS add-on from the repository of the tools.

Licence: none needed, it is in the public domain ([CC0 1.0](../LICENSE)). The figure and its movements were made for this package. Nothing in it comes from the original game.
