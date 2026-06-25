#!/usr/bin/env python3
"""
GIF to Litematica - Y轴（使用模板文件）
最终修正：反转 Z 轴（高度方向）。
"""

import argparse
import json
import math
import os
import sys
import time
import traceback
import gzip
from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

VERSION_DATA = {
    "1.20.1": 3465,
    "1.20.4": 3700,
    "1.21": 3953,
    "1.21.1": 3955,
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

BLOCK_TO_COLOR = {}
for color, block in DEFAULT_COLOR_MAP.items():
    BLOCK_TO_COLOR.setdefault(block, color)


def hex_to_rgb(h):
    h = h.lstrip('#')
    if len(h) != 6: raise ValueError(f"Invalid color: {h}")
    return tuple(int(h[i:i+2], 16) for i in (0,2,4))

def color_distance(a, b):
    return sum((x-y)**2 for x, y in zip(a, b))

def get_block_for_color(rgb, custom=None):
    if custom:
        if rgb in custom: return custom[rgb]
        best = None
        best_dist = float('inf')
        for col, block in custom.items():
            d = color_distance(rgb, col)
            if d < best_dist:
                best_dist = d
                best = block
        if best: return best
    best = None
    best_dist = float('inf')
    for col, block in DEFAULT_COLOR_MAP.items():
        d = color_distance(rgb, col)
        if d < best_dist:
            best_dist = d
            best = block
    return best if best else "minecraft:white_concrete"

def load_litematic(path):
    try:
        with gzip.open(path, 'rb') as f:
            return NBTFile(buffer=f)
    except:
        with open(path, 'rb') as f:
            return NBTFile(buffer=f)

def pack_block_states(indices, bits_per_entry):
    if not indices: return []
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
        val = int.from_bytes(chunk, 'little', signed=False)
        if val >= 2**63:
            val -= 2**64
        long_array.append(val)
    return long_array

def copy_tag(tag):
    """递归复制 NBT 标签"""
    if isinstance(tag, TAG_Compound):
        new = TAG_Compound()
        for key, value in tag.items():
            new[key] = copy_tag(value)
        return new
    elif isinstance(tag, TAG_List):
        new = TAG_List(type(tag[0]) if len(tag) > 0 else TAG_Compound)
        for item in tag:
            new.append(copy_tag(item))
        return new
    elif isinstance(tag, TAG_Int):
        return TAG_Int(tag.value)
    elif isinstance(tag, TAG_Long):
        return TAG_Long(tag.value)
    elif isinstance(tag, TAG_String):
        return TAG_String(tag.value)
    elif isinstance(tag, TAG_Long_Array):
        new = TAG_Long_Array()
        new.value = tag.value[:]
        return new
    else:
        return tag

def build_litematic_from_template(template_nbt, region_data):
    new_root = NBTFile()
    new_root.name = ""

    new_root["Version"] = TAG_Int(template_nbt["Version"].value)
    new_root["SubVersion"] = TAG_Int(template_nbt["SubVersion"].value)
    new_root["MinecraftDataVersion"] = TAG_Int(template_nbt["MinecraftDataVersion"].value)

    old_meta = template_nbt["Metadata"]
    new_meta = TAG_Compound()
    new_meta["EnclosingSize"] = copy_tag(old_meta["EnclosingSize"])
    new_meta["RegionCount"] = TAG_Int(1)
    new_meta["TotalBlocks"] = TAG_Int(region_data['total_blocks'])
    size = old_meta["EnclosingSize"]
    total_volume = abs(size["x"].value) * abs(size["y"].value) * abs(size["z"].value)
    new_meta["TotalVolume"] = TAG_Int(total_volume)
    new_meta["Name"] = TAG_String("Unnamed")
    new_meta["Author"] = TAG_String("")
    new_meta["Description"] = TAG_String("")
    new_meta["TimeCreated"] = TAG_Long(int(time.time()))
    new_meta["TimeModified"] = TAG_Long(int(time.time()))
    new_root["Metadata"] = new_meta

    old_regions = template_nbt["Regions"]
    new_regions = TAG_Compound()
    for region_name in old_regions.keys():
        old_region = old_regions[region_name]
        new_region = TAG_Compound()

        old_pos = old_region["Position"]
        new_pos = TAG_Compound()
        new_pos["x"] = TAG_Int(old_pos["x"].value)
        new_pos["y"] = TAG_Int(old_pos["y"].value)
        new_pos["z"] = TAG_Int(old_pos["z"].value)
        new_region["Position"] = new_pos

        old_size = old_region["Size"]
        new_size = TAG_Compound()
        new_size["x"] = TAG_Int(old_size["x"].value)
        new_size["y"] = TAG_Int(old_size["y"].value)
        new_size["z"] = TAG_Int(old_size["z"].value)
        new_region["Size"] = new_size

        new_palette = TAG_List(TAG_Compound)
        for item in region_data['palette']:
            comp = TAG_Compound()
            comp["Name"] = TAG_String(item)
            new_palette.append(comp)
        new_region["BlockStatePalette"] = new_palette

        indices = region_data['indices']
        palette_size = len(region_data['palette'])
        bits_per_entry = max(1, math.ceil(math.log2(palette_size)))
        long_array = pack_block_states(indices, bits_per_entry)
        new_long = TAG_Long_Array()
        new_long.value = long_array
        new_region["BlockStates"] = new_long

        for name in ["Entities", "TileEntities", "PendingBlockTicks", "PendingFluidTicks"]:
            new_region[name] = TAG_List(TAG_Compound)
            new_region[name].value = []

        new_regions[region_name] = new_region
    new_root["Regions"] = new_regions
    return new_root

def generate_indices_from_template(frames, scale, rotate, custom_map, template_nbt, callback=None):
    region = template_nbt["Regions"]["Unnamed"]
    size = region["Size"]
    w_abs = abs(size["x"].value)
    h_abs = abs(size["y"].value)
    d_abs = abs(size["z"].value)
    total_blocks = w_abs * h_abs * d_abs

    template_palette = [item["Name"].value for item in region["BlockStatePalette"]]
    bits = max(1, math.ceil(math.log2(len(template_palette))))
    long_array = region["BlockStates"].value
    data = bytearray()
    for val in long_array:
        if val < 0:
            val += 1 << 64
        data.extend(val.to_bytes(8, 'little'))
    indices = []
    bit_idx = 0
    for _ in range(total_blocks):
        idx = 0
        for b in range(bits):
            byte_pos = bit_idx // 8
            bit_offset = bit_idx % 8
            if byte_pos < len(data):
                bit_val = (data[byte_pos] >> bit_offset) & 1
                if bit_val:
                    idx |= (1 << b)
            bit_idx += 1
        indices.append(idx)

    block_positions = []
    for i, idx in enumerate(indices):
        if idx != 0:
            x = i % w_abs
            y = (i // w_abs) % h_abs
            z = i // (w_abs * h_abs)
            block_positions.append((x, y, z))

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    W, H = frames[0].size
    new_W = max(1, int(round(W * scale)))
    new_H = max(1, int(round(H * scale)))
    if scale != 1.0:
        new_frames = []
        for f in frames:
            new_frames.append(f.resize((new_W, new_H), Image.NEAREST))
        frames = new_frames
    if rotate:
        frames = [f.rotate(-90, expand=True) for f in frames]
    fW, fH = frames[0].size
    F = len(frames)
    frame_pixels = []
    for frame in frames:
        px = frame.load()
        rows = []
        for y in range(fH):
            row = []
            for x in range(fW):
                rgb = px[x, y]
                block = get_block_for_color(rgb, custom_map)
                if block not in block_to_idx:
                    block_to_idx[block] = len(palette)
                    palette.append(block)
                row.append(block_to_idx[block])
            rows.append(row)
        frame_pixels.append(rows)

    new_indices = [0] * total_blocks
    for (x, y, z) in block_positions:
        frame_idx = y % F
        if frame_idx < F and x < fW and z < fH:
            # 对于 Y 轴模板转换，直接将模板的 x/z 作为图像像素坐标。
            pixel = frame_pixels[frame_idx][z][x]
            new_indices[x + y * w_abs + z * w_abs * h_abs] = pixel

    total_blocks_filled = sum(1 for i in new_indices if i != 0)
    if callback:
        callback(f"填充了 {total_blocks_filled} 个非空气块")
    return new_indices, palette

def convert_gif_to_y_with_template(gif_path, output_path, template_path, scale, first_frame, version,
                                   palette_path=None, rotate=True, callback=None, debug_dir=None):
    try:
        if callback:
            callback("读取 GIF...")
        gif = Image.open(gif_path)
        frames = []
        try:
            while True:
                frame = gif.convert("RGB")
                if frame is None:
                    raise RuntimeError("帧读取失败")
                frames.append(frame)
                gif.seek(gif.tell() + 1)
        except EOFError:
            pass
        if not frames:
            raise RuntimeError("GIF 无帧")
        if first_frame:
            frames = frames[:1]
            if callback:
                callback("仅转换第一帧")
        if callback:
            callback(f"读取到 {len(frames)} 帧")

        custom_map = None
        if palette_path and os.path.exists(palette_path):
            with open(palette_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            custom_map = {}
            for color_hex, block in data.items():
                rgb = hex_to_rgb(color_hex)
                custom_map[rgb] = block
            if callback:
                callback(f"加载调色板: {len(custom_map)} 色")

        if callback:
            callback("加载模板文件...")
        template_nbt = load_litematic(template_path)

        if callback:
            callback("生成块数据...")
        indices, palette = generate_indices_from_template(
            frames, scale, rotate, custom_map, template_nbt, callback
        )

        total_blocks = sum(1 for i in indices if i != 0)
        region_data = {
            'palette': palette,
            'indices': indices,
            'total_blocks': total_blocks,
        }

        if callback:
            callback("构建 Litematica 文件...")
        nbt = build_litematic_from_template(template_nbt, region_data)

        nbt["Metadata"]["Name"].value = os.path.basename(gif_path)
        nbt["Metadata"]["Author"].value = "GIF Converter (Y-axis via template)"
        nbt["Metadata"]["Description"].value = f"{os.path.basename(gif_path)} (Y-axis)"
        nbt["Metadata"]["TimeCreated"].value = int(time.time())
        nbt["Metadata"]["TimeModified"].value = int(time.time())

        if callback:
            callback("写入文件...")
        nbt.write_file(output_path)
        if callback:
            callback("完成！")

        if debug_dir:
            os.makedirs(debug_dir, exist_ok=True)
            debug_path = os.path.join(debug_dir, "debug_y_template.txt")
            with open(debug_path, 'w', encoding='utf-8') as f:
                f.write(f"模板: {template_path}\n")
                f.write(f"尺寸: (w={abs(template_nbt['Regions']['Unnamed']['Size']['x'].value)}, h={abs(template_nbt['Regions']['Unnamed']['Size']['y'].value)}, d={abs(template_nbt['Regions']['Unnamed']['Size']['z'].value)})\n")
                f.write(f"调色板: {palette}\n")
                f.write(f"非空气块数: {total_blocks}\n")
            if callback:
                callback(f"调试信息已保存: {debug_path}")

        return True
    except Exception:
        err = traceback.format_exc()
        with open("error.log", "w", encoding="utf-8") as f:
            f.write(err)
        if callback:
            callback(f"错误！详情已写入 error.log\n{err}")
        raise

def main():
    parser = argparse.ArgumentParser(description="GIF to Litematica - Y轴 (使用模板)")
    parser.add_argument("gif", help="Input GIF file path")
    parser.add_argument("-o", "--output", help="Output .litematic file path")
    parser.add_argument("-t", "--template", required=True, help="Template .litematic file (e.g., good.litematic)")
    parser.add_argument("-s", "--scale", type=float, default=0.25, help="Scale factor")
    parser.add_argument("-v", "--version", type=str, default="1.20.1", help="Minecraft version")
    parser.add_argument("-p", "--palette", help="Custom palette JSON file")
    parser.add_argument("--first-frame", action="store_true", help="Only convert first frame")
    parser.add_argument("--rotate", action="store_true", help="Rotate frames -90 degrees before mapping")
    parser.add_argument("--debug-dir", help="Directory for debug output")
    args = parser.parse_args()

    out = args.output or os.path.splitext(args.gif)[0] + "_y_template.litematic"
    rotate = args.rotate
    def callback(msg):
        print(msg)
    convert_gif_to_y_with_template(args.gif, out, args.template, args.scale, args.first_frame,
                                   args.version, args.palette, rotate, callback, args.debug_dir)

if __name__ == "__main__":
    main()