import argparse
import json
import math
import os
import sys
import time
import itertools
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

# 扩展数据版本
VERSION_DATA = {
    "1.20.1": 3465,
    "1.20.4": 3700,
    "1.21": 3953,
    "1.21.1": 3955,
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
    data_version = VERSION_DATA.get(version_str)
    if data_version is None:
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

def convert_gif(gif_path, output_path, scale, rotate, axis_order, first_frame,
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

    new_W = max(1, int(round(W * scale)))
    new_H = max(1, int(round(H * scale)))
    if scale != 1.0:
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

    total_blocks = final_W * final_H * F
    if callback:
        callback(f"总块数 {total_blocks}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    frame_pixels = [frame.load() for frame in rotated_frames]
    indices = [0] * total_blocks

    ranges = {
        'x': range(final_W),
        'y': range(final_H),
        'z': range(F)
    }
    order_ranges = [ranges[c] for c in axis_order]

    color_cache = {}
    idx = 0
    last_percent = -1
    for comb in itertools.product(*order_ranges):
        coord = dict(zip(axis_order, comb))
        x = coord['x']; y = coord['y']; z = coord['z']
        rgb = frame_pixels[z][x, y]
        block = get_block_for_color(rgb, custom_map, color_cache)
        if block not in block_to_idx:
            block_to_idx[block] = len(palette)
            palette.append(block)
        indices[idx] = block_to_idx[block]
        idx += 1

        if callback and idx % max(1, total_blocks // 100) == 0:
            percent = int(idx / total_blocks * 100)
            if percent != last_percent:
                callback(f"映射颜色... {percent}%")
                last_percent = percent

    non_air_blocks = sum(1 for i in indices if i != 0)

    region_data = {
        'size': [final_W, final_H, F],
        'position': list(pos),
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
        callback("完成！")
    return True

class Gif2LitematicaGUI:
    def __init__(self, root):
        self.root = root
        root.title("GIF 转 Litematica 投影工具")
        root.geometry("620x500")
        root.resizable(False, False)

        self.default_rotate = 90
        self.default_axis = "xzy"
        self.default_scale = 0.25
        self.default_version = "1.20.1"

        self.gif_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.palette_path = tk.StringVar()
        self.scale = tk.DoubleVar(value=self.default_scale)
        self.rotate = tk.IntVar(value=self.default_rotate)
        self.axis = tk.StringVar(value=self.default_axis)
        self.first_frame = tk.BooleanVar(value=False)
        self.version = tk.StringVar(value=self.default_version)
        self.pos_x = tk.IntVar(value=0)
        self.pos_y = tk.IntVar(value=0)
        self.pos_z = tk.IntVar(value=0)

        self.create_widgets()

    def create_widgets(self):
        tk.Label(self.root, text="GIF 转 Litematica 投影", font=("Arial", 16)).pack(pady=10)

        f1 = tk.Frame(self.root); f1.pack(pady=5, fill="x", padx=20)
        tk.Label(f1, text="GIF 文件:").pack(side="left")
        tk.Entry(f1, textvariable=self.gif_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f1, text="浏览...", command=self.browse_gif).pack(side="right")

        f2 = tk.Frame(self.root); f2.pack(pady=5, fill="x", padx=20)
        tk.Label(f2, text="输出路径:").pack(side="left")
        tk.Entry(f2, textvariable=self.output_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f2, text="浏览...", command=self.browse_output).pack(side="right")

        f3 = tk.Frame(self.root); f3.pack(pady=5, fill="x", padx=20)
        tk.Label(f3, text="调色板 JSON:").pack(side="left")
        tk.Entry(f3, textvariable=self.palette_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f3, text="选择...", command=self.browse_palette).pack(side="right")

        f4 = tk.Frame(self.root); f4.pack(pady=5, fill="x", padx=20)
        tk.Label(f4, text="缩放比例:").pack(side="left")
        tk.Scale(f4, from_=0.05, to=1.0, resolution=0.05, orient="horizontal", variable=self.scale, length=150).pack(side="left", padx=10)
        tk.Label(f4, textvariable=self.scale, width=5).pack(side="left")

        f5 = tk.Frame(self.root); f5.pack(pady=5, fill="x", padx=20)
        tk.Label(f5, text="旋转角度:").pack(side="left")
        for angle in [0, 90, 180, 270]:
            tk.Radiobutton(f5, text=f"{angle}°", variable=self.rotate, value=angle).pack(side="left", padx=5)

        f6 = tk.Frame(self.root); f6.pack(pady=5, fill="x", padx=20)
        tk.Label(f6, text="轴顺序:").pack(side="left")
        for axis in ["xyz", "xzy", "yxz", "yzx", "zxy", "zyx"]:
            tk.Radiobutton(f6, text=axis, variable=self.axis, value=axis).pack(side="left", padx=2)
        tk.Label(f6, text="  (默认 xzy+旋转90° = 平铺地面)", fg="gray").pack(side="left")

        # 位置输入框
        f_pos = tk.Frame(self.root); f_pos.pack(pady=5, fill="x", padx=20)
        tk.Label(f_pos, text="放置坐标:").pack(side="left")
        tk.Label(f_pos, text="X:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_x, width=5).pack(side="left", padx=2)
        tk.Label(f_pos, text="Y:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_y, width=5).pack(side="left", padx=2)
        tk.Label(f_pos, text="Z:").pack(side="left")
        tk.Entry(f_pos, textvariable=self.pos_z, width=5).pack(side="left", padx=2)

        tk.Checkbutton(self.root, text="仅转换第一帧（测试用）", variable=self.first_frame).pack(pady=5)

        f7 = tk.Frame(self.root); f7.pack(pady=5, fill="x", padx=20)
        tk.Label(f7, text="Minecraft 版本:").pack(side="left")
        tk.Entry(f7, textvariable=self.version, width=10).pack(side="left", padx=5)

        self.btn_convert = tk.Button(self.root, text="开始转换", command=self.start_conversion, bg="#4CAF50", fg="white", font=("Arial", 12))
        self.btn_convert.pack(pady=10)

        self.status_label = tk.Label(self.root, text="就绪", relief="sunken", anchor="w")
        self.status_label.pack(fill="x", padx=20, pady=5)

        self.progress = ttk.Progressbar(self.root, mode="indeterminate")
        self.progress.pack(fill="x", padx=20, pady=5)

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
        self.root.update()

    def start_conversion(self):
        gif = self.gif_path.get().strip()
        if not gif:
            messagebox.showerror("错误", "请选择 GIF 文件")
            return
        out = self.output_path.get().strip()
        if not out:
            out = os.path.splitext(gif)[0] + ".litematic"
            self.output_path.set(out)

        self.btn_convert.config(state="disabled", text="转换中...")
        self.progress.start(10)

        def worker():
            try:
                def callback(msg):
                    self.root.after(0, lambda: self.update_status(msg))
                convert_gif(
                    gif_path=gif,
                    output_path=out,
                    scale=self.scale.get(),
                    rotate=self.rotate.get(),
                    axis_order=self.axis.get(),
                    first_frame=self.first_frame.get(),
                    version=self.version.get(),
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
        description="GIF to Litematica Converter (默认 rotate=90, axis-order=xzy)",
        epilog="提示：默认配置将图像平铺在地面上。若要墙面竖立，可尝试 --rotate 0 --axis-order xyz"
    )
    parser.add_argument("gif", help="输入 GIF 文件路径")
    parser.add_argument("-o", "--output", help="输出 .litematic 文件路径")
    parser.add_argument("-s", "--scale", type=float, default=0.25, help="缩放比例 (默认: 0.25)")
    parser.add_argument("-v", "--version", type=str, default="1.20.1", help="Minecraft 版本")
    parser.add_argument("--rotate", type=int, choices=[0,90,180,270], default=90, help="顺时针旋转 (默认: 90)")
    parser.add_argument("--axis-order", default="xzy", choices=["xyz","xzy","yxz","yzx","zxy","zyx"],
                        help="轴顺序 (默认: xzy)")
    parser.add_argument("--first-frame", action="store_true", help="仅转换第一帧")
    parser.add_argument("-p", "--palette", help="自定义调色板 JSON 文件")
    parser.add_argument("--pos", type=int, nargs=3, default=[0,0,0], metavar=('X','Y','Z'),
                        help="放置坐标 (默认: 0 0 0)")
    args = parser.parse_args()

    if not args.output:
        args.output = os.path.splitext(args.gif)[0] + ".litematic"

    def callback(msg):
        print(msg)

    try:
        convert_gif(args.gif, args.output, args.scale, args.rotate, args.axis_order,
                    args.first_frame, args.version, args.palette, tuple(args.pos), callback)
        print(f"✅ 成功生成 {args.output}")
    except Exception as e:
        print(f"❌ 错误：{e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main_cli()
    else:
        root = tk.Tk()
        app = Gif2LitematicaGUI(root)
        root.mainloop()
