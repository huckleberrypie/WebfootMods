# The Lilac Letter

Somebody has put a letter under Kit's pillow. It smells of lilac, and nobody wants to have written it. A small mystery that shows what a package needs for one. Its scripts have comments for reading along.

| File | Contents |
|---|---|
| `mod.xml` | Title, first place, the pages of the ending, and the variables that are saved |
| `case/Attic.lua` | The letter under the pillow, and Stirling |
| `case/Livingroom.lua` | Uncle Hendrick, Inky, the desk, and the accusation |
| `case/FrontYard.lua` | Mrs. Howard and Ruthie. The ways out are closed. |
| `case/dialogs.lua` | All texts |
| `case/inventory.lua` | The six pieces of evidence |
| `case/cluebook.lua` | The clue book |
| `case/questions.lua` | The word on the blotting paper |
| `ui/` | Three pictures, 640 x 480 pixels |
| `source/` | The same pictures as drawings (SVG). The game does not read them, and the build does not copy them. |

To play it, switch the package on under **Mods**, then choose **Play** and **User Mysteries**.

How it was made, step by step: `docs/making-mysteries.md` in the repository of the port. It is played automatically by `lilac.txt` and `lilac-wrong-proof.txt` in `tests/play` there, which give away the solution.

Licence: none needed, it is in the public domain ([CC0 1.0](../LICENSE)). Kit, Stirling, Uncle Hendrick and the others are called by name, and the places come from the player's own copy of the game. No file of the game is in this package.
