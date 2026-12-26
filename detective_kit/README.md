# Detective Kit

Kit in a trench coat, with a hat and a magnifying glass. The smallest kind of package: it only replaces files, without a script.

| File | Contents |
|---|---|
| `mod.xml` | Name and description |
| `game/actors/kit/Kit_*.dss` | Seven animations, each with the whole model |
| `game/actors/kit/detective_kit.dstex` | The texture |
| `source/detective_kit.blend` | Model, skeleton and animations for Blender 5.1 or later. The game does not read it, and the build does not copy it. |

To change it, follow the quick start in `docs/making-characters.md` in the repository of the port.

The model, texture and animations were made by a script, `samples/detective_kit.py` in the repository of the tools. Running it again overwrites the Blender file and everything in `game`.

Licence: none needed, it is in the public domain ([CC0 1.0](../LICENSE)). Nothing in this package comes from the original game.
