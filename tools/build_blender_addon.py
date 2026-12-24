#!/usr/bin/env python3
"""Build the installable Blender extension from the scripts in this folder.

    python tools/build_blender_addon.py [output folder]

The zip holds blender_import_webfoot.py (as the package's __init__.py) and the two
modules that it needs, view_webfoot.py and webfoot_dss.py.  Install it as
described in tools/INSTALL_BLENDER_ADDON.md.
"""
import ast
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ID = "webfoot_ds_tools"
FILES = {"blender_import_webfoot.py": "__init__.py",
         "view_webfoot.py": "view_webfoot.py",
         "webfoot_dss.py": "webfoot_dss.py"}
MANIFEST = """schema_version = "1.0.0"

id = "{id}"
version = "{version}"
name = "{name}"
tagline = "Import and export Webfoot DS models and textures"
maintainer = "{author}"
type = "add-on"
tags = ["Import-Export"]
blender_version_min = "{blender}"
license = ["SPDX:GPL-3.0-or-later"]

[permissions]
files = "Read and write models and textures"
"""


def read_info(source):
    """The bl_info dictionary, which holds the version number."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "bl_info":
            return ast.literal_eval(node.value)
    raise SystemExit("bl_info not found")


def build(folder):
    data = {}
    for source, target in FILES.items():
        with open(os.path.join(HERE, source), encoding="utf-8") as f:
            data[target] = f.read()
        compile(data[target], source, "exec")
    info = read_info(data["__init__.py"])
    version, blender = (".".join(map(str, info[k])) for k in ("version", "blender"))
    data["blender_manifest.toml"] = MANIFEST.format(
        id=ID, version=version, blender=blender, name=info["name"], author=info["author"])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "%s-%s.zip" % (ID, version))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(data):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data[name],
                       zipfile.ZIP_DEFLATED)
    return path


if __name__ == "__main__":
    print("Wrote", build(sys.argv[1] if len(sys.argv) > 1
                         else os.path.join(os.path.dirname(HERE), "output")))
