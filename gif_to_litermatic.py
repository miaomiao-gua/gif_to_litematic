#!/usr/bin/env python3
"""
GIF to Litematica Converter - CLI Only
Converts an animated GIF into a .litematic file for Minecraft.
Supports custom axis, direction, sizing, rotation, version, and colour palette.
"""

import argparse
import json
import math
import os
import sys
import time

from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

# ---------- Minecraft data version mappings ----------
VERSION_DATA = {
    "1.20.5": 3839,
    "1.20.4": 3700,
    "1.20.3": 3698,
    "1.20.2": 3578,
    "1.20.1": 3465,
    "1.20": 3463,
    "1.19.4": 3536,
    "1.19.3": 3519,
    "1.19.2": 3519,
    "1.19.1": 3518,
    "1.19": 3517,
    "1.18.2": 3343,
    "1.18.1": 3340,
    "1.18": 3339,
    "1.17.1": 2730,
    "1.17": 2729,
    "1.16.5": 2586,
    "1.16.4": 2584,
    "1.16.3": 2580,
    "1.16.2": 2578,
    "1.16.1": 2568,
    "1.16": 2567,
    "1.15.2": 2230,
    "1.15.1": 2227,
    "1.15": 2226,
    "1.14.4": 1976,
    "1.14.3": 1968,
    "1.14.2": 1963,
    "1.14.1": 1957,
    "1.14": 1952,
    "1.13.2": 1631,
    "1.13.1": 1628,
    "1.13": 1625,
    "1.12.2": 1343,
    "1.12.1": 1341,
    "1.12": 1340,
}
LATEST_DATA_VERSION = max(VERSION_DATA.values())

# ---------- Default colour palette (RGB -> block ID) ----------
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

# ---------- Helper functions ----------
def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    if len(hex_str) != 6:
        raise ValueError(f"Invalid colour format: {hex_str}")
    return tuple(int(hex_str[i:i+2], 16) for i in (0,2,4))

def color_distance(c1, c2):
    return sum((a-b)**2 for a,b in zip(c1,c2))

def get_block_for_color(rgb, custom_map=None, color_cache=None):
    if color_cache is not None and rgb in color_cache:
        return color_cache[rgb]
    block = None
    if custom_map:
        # exact match
        if rgb in custom_map:
            block = custom_map[rgb]
            if color_cache is not None:
                color_cache[rgb] = block
            return block
        # nearest in custom map
        best_dist = float('inf')
        for col, blk in custom_map.items():
            d = color_distance(rgb, col)
            if d < best_dist:
                best_dist = d
                block = blk
        if block is not None:
            if color_cache is not None:
                color_cache[rgb] = block
            return block

    # fallback to default map
    best_dist = float('inf')
    best_block = None
    for col, blk in DEFAULT_COLOR_MAP.items():
        d = color_distance(rgb, col)
        if d < best_dist:
            best_dist = d
            best_block = blk
    if color_cache is not None:
        color_cache[rgb] = best_block
    return best_block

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
    try:
        data_version = int(version_str)
    except ValueError:
        data_version = VERSION_DATA.get(version_str)
        if data_version is None:
            print(f"Warning: unknown version '{version_str}', using latest ({LATEST_DATA_VERSION})")
            data_version = LATEST_DATA_VERSION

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

def load_palette_file(path):
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    custom_map = {}
    for color_hex, block in data.items():
        rgb = hex_to_rgb(color_hex)
        custom_map[rgb] = block
    return custom_map

# ---------- Core conversion function ----------
def convert_gif(gif_path, output_path, target_width, target_height, rotate, axis, direction, first_frame,
                version, palette_path=None, pos=(0,0,0), callback=None):
    if callback:
        callback("Reading GIF...")
    gif = Image.open(gif_path)
    frames = []
    try:
        while True:
            frame = gif.convert("RGB")
            frames.append(frame)
            gif.seek(gif.tell() + 1)
    except EOFError:
        pass
    if not frames:
        raise Exception("GIF contains no frames")

    if first_frame:
        frames = frames[:1]

    W, H = frames[0].size
    F = len(frames)
    if callback:
        callback(f"Processing {W}x{H}, {F} frames")

    custom_map = None
    if palette_path and os.path.exists(palette_path):
        try:
            custom_map = load_palette_file(palette_path)
            if callback:
                callback(f"Loaded palette: {len(custom_map)} colours")
        except Exception as e:
            raise ValueError(f"Failed to load palette: {e}")

    # Resize
    scale_x = target_width / W
    scale_y = target_height / H
    new_W = max(1, int(round(W * scale_x)))
    new_H = max(1, int(round(H * scale_y)))
    if scale_x != 1.0 or scale_y != 1.0:
        frames = [frame.resize((new_W, new_H), Image.NEAREST) for frame in frames]

    # Rotate (clockwise)
    rotated_frames = []
    for frame in frames:
        if rotate == 90:
            rotated = frame.rotate(-90, expand=True)
        elif rotate == 180:
            rotated = frame.rotate(180, expand=True)
        elif rotate == 270:
            rotated = frame.rotate(90, expand=True)
        else:
            rotated = frame
        rotated_frames.append(rotated)

    final_W, final_H = rotated_frames[0].size
    if callback:
        callback(f"Final size: {final_W}x{final_H}")

    # Axis mapping
    if axis == 'x':
        size_x = F
        size_y = final_H
        size_z = final_W
    elif axis == 'y':
        size_x = final_W
        size_y = F
        size_z = final_H
    elif axis == 'z':
        size_x = final_W
        size_y = final_H
        size_z = F
    else:
        raise ValueError(f"Unsupported axis: {axis}")

    total_blocks = size_x * size_y * size_z
    if callback:
        callback(f"Total blocks: {total_blocks}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    frame_pixels = [frame.load() for frame in rotated_frames]
    indices = [0] * total_blocks

    frame_range = range(F) if direction == 1 else range(F-1, -1, -1)

    color_cache = {}
    idx = 0
    last_percent = -1
    total_iter = total_blocks

    # Nested loops according to axis
    if axis == 'x':
        for y in range(size_y):
            for z in range(size_z):
                for x in frame_range:
                    rgb = frame_pixels[x][z, y]
                    block = get_block_for_color(rgb, custom_map, color_cache)
                    if block not in block_to_idx:
                        block_to_idx[block] = len(palette)
                        palette.append(block)
                    indices[idx] = block_to_idx[block]
                    idx += 1
                    if callback and idx % max(1, total_iter // 100) == 0:
                        percent = int(idx / total_iter * 100)
                        if percent != last_percent:
                            callback(f"Mapping colours... {percent}%")
                            last_percent = percent
    elif axis == 'y':
        for y in frame_range:
            for z in range(size_z):
                for x in range(size_x):
                    rgb = frame_pixels[y][x, z]
                    block = get_block_for_color(rgb, custom_map, color_cache)
                    if block not in block_to_idx:
                        block_to_idx[block] = len(palette)
                        palette.append(block)
                    indices[idx] = block_to_idx[block]
                    idx += 1
                    if callback and idx % max(1, total_iter // 100) == 0:
                        percent = int(idx / total_iter * 100)
                        if percent != last_percent:
                            callback(f"Mapping colours... {percent}%")
                            last_percent = percent
    else:  # axis == 'z'
        for y in range(size_y):
            for z in frame_range:
                for x in range(size_x):
                    rgb = frame_pixels[z][x, y]
                    block = get_block_for_color(rgb, custom_map, color_cache)
                    if block not in block_to_idx:
                        block_to_idx[block] = len(palette)
                        palette.append(block)
                    indices[idx] = block_to_idx[block]
                    idx += 1
                    if callback and idx % max(1, total_iter // 100) == 0:
                        percent = int(idx / total_iter * 100)
                        if percent != last_percent:
                            callback(f"Mapping colours... {percent}%")
                            last_percent = percent

    non_air_blocks = sum(1 for i in indices if i != 0)

    region_data = {
        'size': [size_x, size_y, size_z],
        'position': list(pos),
        'palette': palette,
        'indices': indices,
        'total_blocks': non_air_blocks
    }

    metadata = {
        "Name": os.path.basename(gif_path),
        "Author": "GIF Converter (CLI)",
        "Description": f"Converted from {os.path.basename(gif_path)} ({axis.upper()}-axis, {'forward' if direction==1 else 'reverse'})",
        "TimeCreated": int(time.time()),
        "TimeModified": int(time.time())
    }

    if callback:
        callback("Building Litematica file...")
    nbt = build_litematic(version, region_data, metadata)
    if callback:
        callback("Writing file...")
    nbt.write_file(output_path)
    if callback:
        callback("Done.")
    return True

# ---------- Command-line entry ----------
def main():
    parser = argparse.ArgumentParser(
        description="GIF to Litematica Converter (CLI only)",
        epilog="Example: %(prog)s demo.gif --size 32 --axis z --rotate 90"
    )
    parser.add_argument("gif", help="Input GIF file")
    parser.add_argument("-o", "--output", help="Output .litematic file path")
    parser.add_argument("--size", type=int, help="Target side length (square), overrides --width/--height")
    parser.add_argument("--width", type=int, default=16, help="Target width in blocks (default: 16)")
    parser.add_argument("--height", type=int, default=16, help="Target height in blocks (default: 16)")
    parser.add_argument("-v", "--version", default="1.20.1",
                        help="Minecraft version (e.g. 1.20.1) or data version number, or 'latest'")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0,
                        help="Clockwise rotation (default: 0)")
    parser.add_argument("--axis", choices=['x','y','z'], default='y',
                        help="Time axis (default: y)")
    parser.add_argument("--direction", type=int, choices=[1, -1], default=1,
                        help="Forward=1, reverse=-1 (default: 1)")
    parser.add_argument("--first-frame", action="store_true",
                        help="Convert only the first frame (testing)")
    parser.add_argument("-p", "--palette", help="Custom palette JSON file")
    parser.add_argument("--pos", type=int, nargs=3, default=[0,0,0],
                        metavar=('X','Y','Z'), help="Placement offset (default: 0 0 0)")
    args = parser.parse_args()

    if args.output is None:
        args.output = os.path.splitext(args.gif)[0] + ".litematic"

    # Determine dimensions
    if args.size is not None:
        target_width = args.size
        target_height = args.size
    else:
        target_width = args.width
        target_height = args.height

    # Resolve version
    if args.version.lower() == "latest":
        version = str(LATEST_DATA_VERSION)
    else:
        version = args.version

    # Simple callback for console output
    def callback(msg):
        print(msg)

    try:
        convert_gif(
            gif_path=args.gif,
            output_path=args.output,
            target_width=target_width,
            target_height=target_height,
            rotate=args.rotate,
            axis=args.axis,
            direction=args.direction,
            first_frame=args.first_frame,
            version=version,
            palette_path=args.palette,
            pos=tuple(args.pos),
            callback=callback
        )
        print(f"Successfully generated {args.output}")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()