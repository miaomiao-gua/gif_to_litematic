#!/usr/bin/env python3
"""
GIF to Litematica Converter - CLI Version
Default parameters: --rotate 90 --axis-order xzy
"""

import argparse
import json
import math
import os
import sys
import time
import itertools
from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

VERSION_DATA = {
    "1.20.1": 3465,
    "1.20.4": 3700,
}

DEFAULT_COLOR_MAP = {
    (255,255,255): "minecraft:white_concrete",
    (240,118,19): "minecraft:orange_concrete",
    (192,50,200): "minecraft:magenta_concrete",
    (58,178,226): "minecraft:light_blue_concrete",
    (241,196,15): "minecraft:yellow_concrete",
    (45,211,197): "minecraft:lime_concrete",
    (236,127,200): "minecraft:pink_concrete",
    (142,142,142): "minecraft:gray_concrete",
    (212,212,212): "minecraft:light_gray_concrete",
    (22,156,157): "minecraft:cyan_concrete",
    (125,60,185): "minecraft:purple_concrete",
    (45,47,146): "minecraft:blue_concrete",
    (130,84,50): "minecraft:brown_concrete",
    (51,144,52): "minecraft:green_concrete",
    (153,30,31): "minecraft:red_concrete",
    (25,25,25): "minecraft:black_concrete",
    (255,0,0): "minecraft:red_concrete",
    (0,255,0): "minecraft:green_concrete",
    (0,0,255): "minecraft:blue_concrete",
    (255,255,0): "minecraft:yellow_concrete",
    (255,0,255): "minecraft:magenta_concrete",
    (0,255,255): "minecraft:cyan_concrete",
    (0,0,0): "minecraft:black_concrete",
    (128,128,128): "minecraft:gray_concrete",
    (192,192,192): "minecraft:light_gray_concrete",
}

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    if len(hex_str) != 6:
        raise ValueError(f"Invalid color format: {hex_str}")
    return tuple(int(hex_str[i:i+2], 16) for i in (0,2,4))

def color_distance(c1, c2):
    return sum((a-b)**2 for a,b in zip(c1,c2))

def get_block_for_color(rgb, custom_map=None):
    if custom_map:
        if rgb in custom_map:
            return custom_map[rgb]
        best = None
        best_dist = float('inf')
        for col, block in custom_map.items():
            d = color_distance(rgb, col)
            if d < best_dist:
                best_dist = d
                best = block
        if best is not None:
            return best
    best = None
    best_dist = float('inf')
    for col, block in DEFAULT_COLOR_MAP.items():
        d = color_distance(rgb, col)
        if d < best_dist:
            best_dist = d
            best = block
    return best

def pack_block_states(indices, bits_per_entry):
    if not indices:
        return []
    total_bits = len(indices) * bits_per_entry
    bytes_needed = (total_bits + 7) // 8
    data = bytearray(bytes_needed)
    bit_index = 0
    for idx in indices:
        for i in range(bits_per_entry):
            if (idx >> i) & 1:
                byte_pos = bit_index // 8
                bit_offset = bit_index % 8
                data[byte_pos] |= (1 << bit_offset)
            bit_index += 1
    long_array = []
    for i in range(0, len(data), 8):
        chunk = data[i:i+8]
        if len(chunk) < 8:
            chunk += b'\x00' * (8 - len(chunk))
        val = int.from_bytes(chunk, byteorder='little', signed=False)
        if val >= 2**63:
            val -= 2**64
        long_array.append(val)
    return long_array

def build_litematic(version_str, region_data, metadata):
    data_version = VERSION_DATA.get(version_str, 3465)
    size = region_data['size']
    total_volume = size[0] * size[1] * size[2]

    root = NBTFile()
    root.name = ""

    root["Version"] = TAG_Int(6)
    root["SubVersion"] = TAG_Int(1)
    root["MinecraftDataVersion"] = TAG_Int(data_version)

    meta = TAG_Compound()
    meta["Name"] = TAG_String(metadata.get("Name", "Unnamed"))
    meta["Author"] = TAG_String(metadata.get("Author", ""))
    meta["Description"] = TAG_String(metadata.get("Description", ""))
    meta["TimeCreated"] = TAG_Long(int(metadata.get("TimeCreated", 0)))
    meta["TimeModified"] = TAG_Long(int(metadata.get("TimeModified", 0)))
    meta["TotalBlocks"] = TAG_Int(region_data.get('total_blocks', total_volume))
    meta["TotalVolume"] = TAG_Int(total_volume)
    meta["RegionCount"] = TAG_Int(1)

    enc_size = TAG_Compound()
    enc_size["x"] = TAG_Int(size[0])
    enc_size["y"] = TAG_Int(size[1])
    enc_size["z"] = TAG_Int(size[2])
    meta["EnclosingSize"] = enc_size
    root["Metadata"] = meta

    regions = TAG_Compound()
    region = TAG_Compound()

    pos = TAG_Compound()
    pos["x"] = TAG_Int(region_data['position'][0])
    pos["y"] = TAG_Int(region_data['position'][1])
    pos["z"] = TAG_Int(region_data['position'][2])
    region["Position"] = pos

    reg_size = TAG_Compound()
    reg_size["x"] = TAG_Int(size[0])
    reg_size["y"] = TAG_Int(size[1])
    reg_size["z"] = TAG_Int(size[2])
    region["Size"] = reg_size

    palette_list = TAG_List(TAG_Compound)
    palette_list.value = []
    for item in region_data['palette']:
        comp = TAG_Compound()
        comp["Name"] = TAG_String(item)
        palette_list.append(comp)
    region["BlockStatePalette"] = palette_list

    indices = region_data['indices']
    palette_size = len(region_data['palette'])
    bits_per_entry = max(1, math.ceil(math.log2(palette_size)))
    long_array = pack_block_states(indices, bits_per_entry)
    long_tag = TAG_Long_Array()
    long_tag.value = long_array
    region["BlockStates"] = long_tag

    for name in ["Entities", "TileEntities", "PendingBlockTicks", "PendingFluidTicks"]:
        lst = TAG_List(TAG_Compound)
        lst.value = []
        region[name] = lst

    regions["Unnamed"] = region
    root["Regions"] = regions
    return root

def main():
    parser = argparse.ArgumentParser(description="Convert GIF to Litematica projection (default: rotate=90, axis-order=xzy)")
    parser.add_argument("gif", help="Input GIF file path")
    parser.add_argument("-o", "--output", help="Output .litematic file path")
    parser.add_argument("-s", "--scale", type=float, default=0.25, help="Scale factor (default: 0.25)")
    parser.add_argument("-v", "--version", type=str, default="1.20.1", help="Minecraft version")
    parser.add_argument("-p", "--palette", help="Custom palette JSON file")
    parser.add_argument("--name", default="GIF Projection", help="Projection name")
    parser.add_argument("--author", default="GIF Converter", help="Author name")
    parser.add_argument("--axis-order", default="xzy", choices=["xyz","xzy","yxz","yzx","zxy","zyx"],
                        help="Order of axes: x=width, y=height, z=frames (default: xzy)")
    parser.add_argument("--first-frame", action="store_true", help="Only convert the first frame (depth=1)")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=90,
                        help="Rotate the image clockwise (default: 90)")
    args = parser.parse_args()

    try:
        gif = Image.open(args.gif)
    except Exception as e:
        print(f"Error opening GIF: {e}")
        sys.exit(1)

    frames = []
    try:
        while True:
            frame = gif.convert("RGB")
            frames.append(frame)
            gif.seek(gif.tell() + 1)
    except EOFError:
        pass

    if not frames:
        print("No frames found in GIF.")
        sys.exit(1)

    if args.first_frame:
        frames = frames[:1]
        print("Only converting first frame.")

    W, H = frames[0].size
    F = len(frames)
    print(f"Processing: {W}x{H}, {F} frames")

    scale = args.scale
    new_W = max(1, int(round(W * scale)))
    new_H = max(1, int(round(H * scale)))

    # Resize + PIL rotation
    rotate_angle = args.rotate
    rotated_frames = []
    for frame in frames:
        if scale != 1.0:
            scaled = frame.resize((new_W, new_H), Image.NEAREST)
        else:
            scaled = frame
        if rotate_angle == 90:
            rotated = scaled.rotate(-90, expand=True)  # clockwise
        elif rotate_angle == 180:
            rotated = scaled.rotate(180, expand=True)
        elif rotate_angle == 270:
            rotated = scaled.rotate(90, expand=True)   # counter-clockwise = clockwise 270
        else:
            rotated = scaled
        rotated_frames.append(rotated)

    final_W, final_H = rotated_frames[0].size
    print(f"Final size: {final_W}x{final_H}, frames: {F}")

    custom_map = None
    if args.palette:
        try:
            with open(args.palette, 'r') as f:
                data = json.load(f)
            custom_map = {}
            for color_hex, block_info in data.items():
                rgb = hex_to_rgb(color_hex)
                custom_map[rgb] = block_info
        except Exception as e:
            print(f"Error loading palette: {e}")
            sys.exit(1)

    total_blocks = final_W * final_H * F
    print(f"Total blocks: {total_blocks}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}

    frame_pixels = [frame.load() for frame in rotated_frames]
    indices = [0] * total_blocks

    # Generate indices according to axis order
    axis_order = args.axis_order
    ranges = {
        'x': range(final_W),
        'y': range(final_H),
        'z': range(F)
    }
    order_ranges = [ranges[c] for c in axis_order]

    idx = 0
    for comb in itertools.product(*order_ranges):
        coord = dict(zip(axis_order, comb))
        x = coord['x']; y = coord['y']; z = coord['z']
        rgb = frame_pixels[z][x, y]
        block = get_block_for_color(rgb, custom_map)
        if block not in block_to_idx:
            block_to_idx[block] = len(palette)
            palette.append(block)
        indices[idx] = block_to_idx[block]
        idx += 1

    non_air_blocks = sum(1 for i in indices if i != 0)

    region_data = {
        'size': [final_W, final_H, F],
        'position': [0, 0, 0],
        'palette': palette,
        'indices': indices,
        'total_blocks': non_air_blocks
    }

    metadata = {
        "Name": args.name,
        "Author": args.author,
        "Description": f"Converted from {os.path.basename(args.gif)} with scale {scale}",
        "TimeCreated": int(time.time()),
        "TimeModified": int(time.time())
    }

    nbt = build_litematic(args.version, region_data, metadata)

    output_path = args.output
    if not output_path:
        base = os.path.splitext(args.gif)[0]
        output_path = base + ".litematic"

    nbt.write_file(output_path)
    print(f"✅ Successfully generated {output_path}")

if __name__ == "__main__":
    main()