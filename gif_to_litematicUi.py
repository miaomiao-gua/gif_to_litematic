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
from functools import lru_cache

from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

# 扩展数据版本（参考 Minecraft Wiki）
VERSION_DATA = {
    "1.20.1": 3465,
    "1.20.4": 3700,
    "1.21": 3953,
    "1.21.1": 3955,
}
LATEST_DATA_VERSION = max(VERSION_DATA.values())  # 用作未知版本的备选

# 默认颜色 -> 方块映射（保留多色调以增强匹配能力）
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

def get_block_for_color(rgb, custom_map=None, color_cache=None):
    """
    返回 RGB 颜色对应的方块名称。
    若提供 color_cache 字典，则优先从缓存获取，否则计算后存入。
    """
    if color_cache is not None and rgb in color_cache:
        return color_cache[rgb]

    block = None
    # 自定义映射精确匹配
    if custom_map:
        if rgb in custom_map:
            block = custom_map[rgb]
            if color_cache is not None:
                color_cache[rgb] = block
            return block
        # 自定义映射最近邻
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

    # 默认映射最近邻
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


def get_axis_sizes(image_w, image_h, frame_count, time_axis):
    if time_axis == 'x':
        return [frame_count, image_h, image_w]
    if time_axis == 'y':
        return [image_w, frame_count, image_h]
    return [image_w, image_h, frame_count]


def compute_pixel_from_coord(coord, time_axis):
    if time_axis == 'x':
        frame_idx = coord['x']
        pixel_x = coord['z']
        pixel_y = coord['y']
    elif time_axis == 'y':
        frame_idx = coord['y']
        pixel_x = coord['x']
        pixel_y = coord['z']
    else:
        frame_idx = coord['z']
        pixel_x = coord['x']
        pixel_y = coord['y']
    return frame_idx, pixel_x, pixel_y


def build_litematic(version_str, region_data, metadata):
    # 版本检查与回退
    data_version = VERSION_DATA.get(version_str)
    if data_version is None:
        data_version = LATEST_DATA_VERSION
        print(f"⚠️  未知版本 {version_str}，使用最新数据版本 {data_version}")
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

def convert_gif(gif_path, output_path, scale, rotate, axis_order, first_frame,
                version, palette_path=None, time_axis='z', reverse_time=False, pos=(0,0,0), callback=None):
    """核心转换逻辑，支持位置、缓存及进度回调"""
    if callback:
        callback("读取 GIF...")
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
        raise Exception("GIF 中没有帧")

    if first_frame:
        frames = frames[:1]

    W, H = frames[0].size
    F = len(frames)
    if callback:
        callback(f"处理 {W}x{H}, {F} 帧")

    # 自定义调色板
    custom_map = None
    if palette_path and os.path.exists(palette_path):
        try:
            with open(palette_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            custom_map = {}
            for color_hex, block in data.items():
                rgb = hex_to_rgb(color_hex)
                custom_map[rgb] = block
            if callback:
                callback(f"加载调色板：{len(custom_map)} 种颜色")
        except json.JSONDecodeError as e:
            raise ValueError(f"调色板 JSON 格式错误：{e}")
        except Exception as e:
            raise ValueError(f"读取调色板失败：{e}")

    # 缩放
    new_W = max(1, int(round(W * scale)))
    new_H = max(1, int(round(H * scale)))
    if scale != 1.0:
        frames = [frame.resize((new_W, new_H), Image.NEAREST) for frame in frames]

    # 旋转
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
        callback(f"最终尺寸 {final_W}x{final_H}")

    size_x, size_y, size_z = get_axis_sizes(final_W, final_H, F, time_axis)
    total_blocks = size_x * size_y * size_z
    if callback:
        callback(f"总块数 {total_blocks}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    frame_pixels = [frame.load() for frame in rotated_frames]

    ranges = {
        'x': range(size_x),
        'y': range(size_y),
        'z': range(size_z)
    }
    order_ranges = [ranges[c] for c in axis_order]

    # 颜色缓存，避免重复计算最近邻
    color_cache = {}

    # 进度条设置（优先使用 tqdm）
    try:
        from tqdm import tqdm
        pbar = tqdm(total=total_blocks, unit='blk', desc="映射颜色")
        use_tqdm = True
    except ImportError:
        pbar = None
        use_tqdm = False
        last_percent = -1

    indices = [0] * total_blocks
    idx = 0
    for comb in itertools.product(*order_ranges):
        coord = dict(zip(axis_order, comb))
        if reverse_time:
            coord[time_axis] = (ranges[time_axis][-1] - coord[time_axis]) if len(ranges[time_axis]) else coord[time_axis]

        frame_idx, pixel_x, pixel_y = compute_pixel_from_coord(coord, time_axis)
        rgb = frame_pixels[frame_idx][pixel_x, pixel_y]
        block = get_block_for_color(rgb, custom_map, color_cache)
        if block not in block_to_idx:
            block_to_idx[block] = len(palette)
            palette.append(block)

        linear_index = coord['x'] + coord['y'] * size_x + coord['z'] * size_x * size_y
        indices[linear_index] = block_to_idx[block]
        idx += 1

        if use_tqdm:
            pbar.update(1)
        else:
            percent = int(idx / total_blocks * 100)
            if percent != last_percent:
                if callback:
                    callback(f"映射颜色... {percent}%")
                last_percent = percent

    if pbar:
        pbar.close()

    non_air_blocks = sum(1 for i in indices if i != 0)

    region_data = {
        'size': [final_W, final_H, F],
        'position': list(pos),   # 使用外部传入的位置
        'palette': palette,
        'indices': indices,
        'total_blocks': non_air_blocks
    }

    metadata = {
        "Name": os.path.basename(gif_path),
        "Author": "GIF Converter",
        "Description": f"Converted from {os.path.basename(gif_path)}",
        "TimeCreated": int(time.time()),
        "TimeModified": int(time.time())
    }

    if callback:
        callback("构建 Litematica 文件...")
    nbt = build_litematic(version, region_data, metadata)
    if callback:
        callback("写入文件...")
    nbt.write_file(output_path)
    if callback:
        callback("✅ 完成！")
    return True

def main():
    parser = argparse.ArgumentParser(
        description="将 GIF 转换为 Litematica 投影（像素画分层蓝图）",
        epilog="提示：默认 --rotate 90 --axis-order xzy 可使图像平铺在地面上（Y 轴为高度），"
               "若需竖立墙面请尝试 --rotate 0 --axis-order xyz"
    )
    parser.add_argument("gif", help="输入 GIF 文件路径")
    parser.add_argument("-o", "--output", help="输出 .litematic 文件路径")
    parser.add_argument("-s", "--scale", type=float, default=0.25, help="缩放比例 (默认: 0.25)")
    parser.add_argument("-v", "--version", type=str, default="1.20.1", help="Minecraft 版本 (如 1.20.1, 1.21)")
    parser.add_argument("-p", "--palette", help="自定义调色板 JSON 文件")
    parser.add_argument("--name", default="GIF Projection", help="投影名称")
    parser.add_argument("--author", default="GIF Converter", help="作者名称")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=90,
                        help="顺时针旋转角度 (默认: 90)")
    parser.add_argument("--axis-order", default="xzy",
                        choices=["xyz","xzy","yxz","yzx","zxy","zyx"],
                        help="遍历顺序，影响输出方向，x=宽, y=高, z=帧数 (默认: xzy)")
    parser.add_argument("--time-axis", default="z", choices=["x","y","z"],
                        help="时间轴对应的 Litematica 轴 (默认: z)")
    parser.add_argument("--reverse-time", action="store_true",
                        help="反转时间轴方向（例如 Y-）")
    parser.add_argument("--first-frame", action="store_true", help="仅转换第一帧 (深度=1)")
    parser.add_argument("--pos", type=int, nargs=3, default=[0, 0, 0],
                        metavar=('X', 'Y', 'Z'),
                        help="投影放置坐标 (默认: 0 0 0)")
    args = parser.parse_args()

    output = args.output or os.path.splitext(args.gif)[0] + ".litematic"

    def callback(msg):
        print(msg)

    try:
        convert_gif(
            gif_path=args.gif,
            output_path=output,
            scale=args.scale,
            rotate=args.rotate,
            axis_order=args.axis_order,
            first_frame=args.first_frame,
            version=args.version,
            palette_path=args.palette,
            time_axis=args.time_axis,
            reverse_time=args.reverse_time,
            pos=tuple(args.pos),
            callback=callback
        )
        print(f"✅ 成功生成 {output}")
    except Exception as e:
        print(f"❌ 转换失败：{e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()