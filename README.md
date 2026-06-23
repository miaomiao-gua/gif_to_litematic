# GIF to Litematica Converter

Convert animated GIFs into 3D Litematica schematics for Minecraft. Each frame becomes a layer along the Z-axis.

## Features

- Convert GIFs to 3D schematics (each frame = one Z-layer)
- Choose axis order (xyz, xzy, yxz, yzx, zxy, zyx)(xzy is the best)
- Custom color palette via JSON
- Rotate image (0°, 90°, 180°, 270°)(90 is the best)
- Scale output
- GUI and CLI versions

## Installation

Requires Python 3.8+:

```bash
git clone https://github.com/miaomiao-gua/gif_to_litematic.git
cd gif_to_litematic
pip install pillow nbt
Usage
GUI
Run the executable without arguments:

bash
gif_to_litematic_gui.exe
Command Line
bash
python gif_to_litematic.py input.gif -s 0.25 -o output.litematic
Options:

gif : Input GIF file (required)

-o, --output : Output .litematic path (default: input name + .litematic)

-s, --scale : Scale factor (0.05–1.0, default: 0.25)

-v, --version : Minecraft version (default: 1.20.1)

-p, --palette : Custom palette JSON file

--rotate : Rotate clockwise (0/90/180/270, default: 90)

--axis-order : Axis order (default: xzy)

--first-frame : Only convert the first frame

Custom Palette
Create a JSON file mapping hex colors to block IDs:

json
{
  "#FF0000": "minecraft:red_concrete",
  "#00FF00": "minecraft:lime_concrete"
}
If a color is not found, the tool uses the closest match.

A ready-to-use palette_32.json is included.

Output
Place the generated .litematic file in .minecraft/schematics/. In-game, open Litematica (M key), load the schematic, and place it.

Requirements
Python 3.8+

pillow

nbt

License
MIT License – see the LICENSE file.

Acknowledgments
Litematica mod

Pillow library