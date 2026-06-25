import argparse
import json
import math
import os
import sys
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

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
        raise ValueError(f"无效的颜色格式: {hex_str}")
    return tuple(int(hex_str[i:i+2], 16) for i in (0,2,4))

def color_distance(c1, c2):
    return sum((a-b)**2 for a,b in zip(c1,c2))

def get_block_for_color(rgb, custom_map=None, color_cache=None):
    if color_cache is not None and rgb in color_cache:
        return color_cache[rgb]
    block = None
    if custom_map:
        if rgb in custom_map:
            block = custom_map[rgb]
            if color_cache is not None:
                color_cache[rgb] = block
            return block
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
            print(f"警告：未知版本 '{version_str}'，使用最新数据版本 {LATEST_DATA_VERSION}")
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

def convert_gif(gif_path, output_path, target_width, target_height, rotate, axis, direction, first_frame,
                version, palette_path=None, pos=(0,0,0), callback=None):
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

    custom_map = None
    if palette_path and os.path.exists(palette_path):
        try:
            custom_map = load_palette_file(palette_path)
            if callback:
                callback(f"加载调色板：{len(custom_map)} 种颜色")
        except json.JSONDecodeError as e:
            raise ValueError(f"调色板 JSON 格式错误：{e}")
        except Exception as e:
            raise ValueError(f"读取调色板失败：{e}")

    scale_x = target_width / W
    scale_y = target_height / H
    new_W = max(1, int(round(W * scale_x)))
    new_H = max(1, int(round(H * scale_y)))
    if scale_x != 1.0 or scale_y != 1.0:
        frames = [frame.resize((new_W, new_H), Image.NEAREST) for frame in frames]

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
        raise ValueError(f"不支持的轴: {axis}")

    total_blocks = size_x * size_y * size_z
    if callback:
        callback(f"总块数 {total_blocks}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    frame_pixels = [frame.load() for frame in rotated_frames]
    indices = [0] * total_blocks

    frame_range = range(F) if direction == 1 else range(F-1, -1, -1)

    color_cache = {}
    idx = 0
    last_percent = -1
    total_iter = total_blocks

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
                            callback(f"映射颜色... {percent}%")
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
                            callback(f"映射颜色... {percent}%")
                            last_percent = percent
    else:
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
                            callback(f"映射颜色... {percent}%")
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
        "Author": "GIF Converter",
        "Description": f"Converted from {os.path.basename(gif_path)} ({axis.upper()}-axis time, {'forward' if direction==1 else 'reverse'})",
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
        callback("完成！")
    return True

class Gif2LitematicaGUI:
    def __init__(self, root):
        self.root = root
        root.title("GIF 转 Litematica")
        root.geometry("600x600")
        root.resizable(False, False)

        self.default_rotate = 0
        self.default_size = 16
        self.default_version = "1.20.1"
        self.default_axis = "y"

        self.gif_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.palette_path = tk.StringVar()
        self.size = tk.IntVar(value=self.default_size)          
        self.rotate = tk.IntVar(value=self.default_rotate)
        self.axis = tk.StringVar(value=self.default_axis)
        self.first_frame = tk.BooleanVar(value=False)
        self.version = tk.StringVar(value=self.default_version)
        self.pos_x = tk.IntVar(value=0)
        self.pos_y = tk.IntVar(value=0)
        self.pos_z = tk.IntVar(value=0)
        self.direction = tk.IntVar(value=1)

        self.main_frame = tk.Frame(root)
        self.main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.create_widgets()

    def create_widgets(self):
        tk.Label(self.main_frame, text="GIF → Litematica (选择时间轴方向)", font=("Arial", 16)).pack(pady=(0,10))

        f1 = tk.Frame(self.main_frame); f1.pack(pady=4, fill="x")
        tk.Label(f1, text="GIF文件路径:", width=12, anchor="w").pack(side="left")
        tk.Entry(f1, textvariable=self.gif_path).pack(side="left", expand=True, fill="x")
        tk.Button(f1, text="浏览...", command=self.browse_gif).pack(side="right")

        f2 = tk.Frame(self.main_frame); f2.pack(pady=4, fill="x")
        tk.Label(f2, text="文件输出路径:", width=12, anchor="w").pack(side="left")
        tk.Entry(f2, textvariable=self.output_path).pack(side="left", expand=True, fill="x")
        tk.Button(f2, text="浏览...", command=self.browse_output).pack(side="right")

        f3 = tk.Frame(self.main_frame); f3.pack(pady=4, fill="x")
        tk.Label(f3, text="自定义调色板:", width=12, anchor="w").pack(side="left")
        tk.Entry(f3, textvariable=self.palette_path).pack(side="left", expand=True, fill="x")
        tk.Button(f3, text="选择...", command=self.browse_palette).pack(side="right")

        f_size = tk.Frame(self.main_frame); f_size.pack(pady=4, fill="x")
        tk.Label(f_size, text="边长 (方块):", width=12, anchor="w").pack(side="left")
        tk.Entry(f_size, textvariable=self.size, width=6).pack(side="left")
        tk.Label(f_size, text="（正方形，宽=高=此值）", fg="gray").pack(side="left", padx=6)

        f5 = tk.Frame(self.main_frame); f5.pack(pady=4, fill="x")
        tk.Label(f5, text="旋转角度(逆时针):", width=12, anchor="w").pack(side="left")
        for angle in [0, 90, 180, 270]:
            tk.Radiobutton(f5, text=f"{angle}°", variable=self.rotate, value=angle).pack(side="left", padx=2)

        f_axis = tk.Frame(self.main_frame); f_axis.pack(pady=4, fill="x")
        tk.Label(f_axis, text="时间轴方向:", width=12, anchor="w").pack(side="left")
        for ax in ['X', 'Y', 'Z']:
            tk.Radiobutton(f_axis, text=ax, variable=self.axis, value=ax.lower()).pack(side="left", padx=8)

        f_dir = tk.Frame(self.main_frame); f_dir.pack(pady=4, fill="x")
        tk.Label(f_dir, text="方向:", width=12, anchor="w").pack(side="left")
        tk.Radiobutton(f_dir, text="正向 (+)", variable=self.direction, value=1).pack(side="left", padx=8)
        tk.Radiobutton(f_dir, text="反向 (-)", variable=self.direction, value=-1).pack(side="left", padx=8)

        f_pos = tk.Frame(self.main_frame); f_pos.pack(pady=4, fill="x")
        tk.Label(f_pos, text="放置坐标:", width=12, anchor="w").pack(side="left")
        tk.Label(f_pos, text="X:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_x, width=5).pack(side="left", padx=2)
        tk.Label(f_pos, text="Y:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_y, width=5).pack(side="left", padx=2)
        tk.Label(f_pos, text="Z:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_z, width=5).pack(side="left", padx=2)

        tk.Checkbutton(self.main_frame, text="仅转换第一帧（测试）", variable=self.first_frame).pack(pady=4)

        f_ver = tk.Frame(self.main_frame); f_ver.pack(pady=4, fill="x")
        tk.Label(f_ver, text="Minecraft 版本:", width=12, anchor="w").pack(side="left")

        version_list = ["latest"] + sorted(VERSION_DATA.keys(), key=lambda v: [int(x) for x in v.split('.')])
        self.version_combo = ttk.Combobox(f_ver, textvariable=self.version, values=version_list, width=14)
        self.version_combo.pack(side="left")
        self.version_combo.set(self.default_version)

        tk.Label(f_ver, text="（或直接输入数据版本号）", fg="gray").pack(side="left", padx=6)

        self.btn_convert = tk.Button(
            self.main_frame,
            text="开始转换",
            command=self.start_conversion,
            bg="#4CAF50",
            fg="white",
            font=("Arial", 14, "bold"),
            height=1,
            width=20
        )
        self.btn_convert.pack(pady=12)

        self.status_label = tk.Label(self.main_frame, text="就绪", relief="sunken", anchor="w")
        self.status_label.pack(fill="x", pady=(5,0))

        self.progress = ttk.Progressbar(self.main_frame, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0,5))

    def browse_gif(self):
        path = filedialog.askopenfilename(filetypes=[("GIF files", "*.gif")])
        if path:
            self.gif_path.set(path)
            base = os.path.splitext(path)[0]
            self.output_path.set(base + ".litematic")

    def browse_output(self):
        path = filedialog.asksaveasfilename(defaultextension=".litematic", filetypes=[("Litematic files", "*.litematic")])
        if path:
            self.output_path.set(path)

    def browse_palette(self):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if path:
            self.palette_path.set(path)

    def update_status(self, text):
        self.status_label.config(text=text)

    def start_conversion(self):
        gif = self.gif_path.get().strip()
        if not gif:
            messagebox.showerror("错误", "请选择 GIF 文件")
            return
        out = self.output_path.get().strip()
        if not out:
            out = os.path.splitext(gif)[0] + ".litematic"
            self.output_path.set(out)

        try:
            sz = self.size.get()
            if sz <= 0:
                raise ValueError("边长必须为正整数")
        except Exception:
            messagebox.showerror("错误", "边长必须为有效的正整数")
            return

        ver = self.version.get().strip()
        if ver.lower() == "latest":
            ver = str(LATEST_DATA_VERSION)

        self.btn_convert.config(state="disabled", text="生成中...")
        self.progress.start(10)

        def worker():
            try:
                def callback(msg):
                    self.root.after(0, lambda: self.update_status(msg))

                convert_gif(
                    gif_path=gif,
                    output_path=out,
                    target_width=sz,
                    target_height=sz,
                    rotate=self.rotate.get(),
                    axis=self.axis.get(),
                    direction=self.direction.get(),
                    first_frame=self.first_frame.get(),
                    version=ver,
                    palette_path=self.palette_path.get() or None,
                    pos=(self.pos_x.get(), self.pos_y.get(), self.pos_z.get()),
                    callback=callback
                )
                self.root.after(0, lambda: messagebox.showinfo("成功", f"转换完成！\n保存至：{out}"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("错误", str(e)))
            finally:
                self.root.after(0, self.finish_conversion)

        threading.Thread(target=worker, daemon=True).start()

    def finish_conversion(self):
        self.progress.stop()
        self.btn_convert.config(state="normal", text="开始转换")
        self.update_status("就绪")

def main_cli():
    parser = argparse.ArgumentParser(
        description="GIF to Litematica (三轴时间轴，支持边长设置)",
        epilog="指定边长则生成正方形图像；也可分别指定宽高。若同时指定 --size 和 --width/--height，以 --size 为准。"
    )
    parser.add_argument("gif", help="输入 GIF 文件路径")
    parser.add_argument("-o", "--output", help="输出 .litematic 文件路径")
    parser.add_argument("--size", type=int, help="目标边长（方块数，正方形）")
    parser.add_argument("--width", type=int, help="目标宽度（方块数）")
    parser.add_argument("--height", type=int, help="目标高度（方块数）")
    parser.add_argument("-v", "--version", type=str, default="1.20.1",
                        help="Minecraft 版本（如 '1.20.1'）或数据版本号（如 '3465'），或 'latest'")
    parser.add_argument("--rotate", type=int, choices=[0,90,180,270], default=0,
                        help="顺时针旋转 (默认: 0)")
    parser.add_argument("--axis", choices=['x','y','z'], default='y',
                        help="时间轴所在轴向 (默认: y)")
    parser.add_argument("--direction", type=int, choices=[1, -1], default=1,
                        help="时间轴方向: 1 正向, -1 反向 (默认: 1)")
    parser.add_argument("--first-frame", action="store_true", help="仅转换第一帧")
    parser.add_argument("-p", "--palette", help="自定义调色板 JSON 文件")
    parser.add_argument("--pos", type=int, nargs=3, default=[0,0,0], metavar=('X','Y','Z'),
                        help="放置坐标 (默认: 0 0 0)")
    args = parser.parse_args()

    if args.size is not None:
        target_width = args.size
        target_height = args.size
    else:
        target_width = args.width if args.width is not None else 16
        target_height = args.height if args.height is not None else 16

    if args.output is None:
        args.output = os.path.splitext(args.gif)[0] + ".litematic"

    if args.version.lower() == "latest":
        version = str(LATEST_DATA_VERSION)
    else:
        version = args.version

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
        print(f"成功生成 {args.output}")
    except Exception as e:
        print(f"错误：{e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main_cli()
    else:
        root = tk.Tk()
        app = Gif2LitematicaGUI(root)
        root.mainloop()