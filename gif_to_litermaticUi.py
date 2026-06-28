#!/usr/bin/env python3
import argparse
import json
import math
import os
import sys
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from collections import Counter
from PIL import Image, ImageTk
import cv2
from nbt.nbt import NBTFile, TAG_Compound, TAG_List, TAG_String, TAG_Int, TAG_Long, TAG_Long_Array

# ========== 版本数据 ==========
VERSION_DATA = {
    "1.20.1": 3465,
    "1.20.4": 3700,
    "1.21": 3953,
    "1.21.1": 3955,
}

# ========== 默认颜色映射 ==========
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
        raise ValueError(f"Invalid color: {hex_str}")
    return tuple(int(hex_str[i:i+2], 16) for i in (0,2,4))

def color_distance(a, b):
    return sum((x-y)**2 for x, y in zip(a, b))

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
    return best if best else "minecraft:white_concrete"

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

# ========== 图像处理 ==========
def resize_to_target(img, target_w, target_h):
    if target_w <= 0 or target_h <= 0:
        return img
    return img.resize((target_w, target_h), Image.LANCZOS)

# ========== 帧提取 ==========
def load_gif_frames(path):
    gif = Image.open(path)
    frames = []
    try:
        while True:
            frame = gif.convert("RGB")
            frames.append(frame)
            gif.seek(gif.tell() + 1)
    except EOFError:
        pass
    return frames

def load_video_frames(path, max_frames=300):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total == 0:
        raise RuntimeError("视频帧数为0")
    step = max(1, total // max_frames) if total > max_frames else 1
    frames = []
    count = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if count % step == 0:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            frames.append(img)
            if len(frames) >= max_frames:
                break
        count += 1
    cap.release()
    return frames

def load_frames_from_file(path, max_frames=300):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.gif':
        return load_gif_frames(path)
    elif ext in ('.mp4', '.avi', '.mov', '.mkv', '.webm'):
        return load_video_frames(path, max_frames)
    else:
        raise ValueError(f"不支持的文件格式: {ext}")

# ========== 核心转换 ==========
def convert_frames_to_litematic(frames, target_w, target_h, rotate_angle, orientation, first_frame, version,
                                custom_map, callback=None):
    if not frames:
        raise ValueError("帧列表为空！")
    if first_frame:
        frames = frames[:1]

    # 缩放到目标尺寸
    if target_w > 0 and target_h > 0:
        if callback:
            callback(f"缩放至 {target_w}x{target_h}")
        frames = [resize_to_target(f, target_w, target_h) for f in frames]
    else:
        if callback:
            callback("保持原始尺寸")

    # 旋转
    if rotate_angle != 0:
        rot_frames = [f.rotate(-rotate_angle, expand=True) for f in frames]
        frames = rot_frames

    fW, fH = frames[0].size
    F = len(frames)

    if callback:
        callback(f"帧尺寸: {fW}x{fH}, 帧数: {F}")

    palette = ["minecraft:air"]
    block_to_idx = {"minecraft:air": 0}
    frame_blocks = []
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
        frame_blocks.append(rows)

    if callback:
        callback(f"调色板大小: {len(palette)}")

    if orientation == 'x+':
        size = (F, fH, fW)
        indices = [0] * (F * fH * fW)
        for x in range(F):
            frame = frame_blocks[x]
            for z in range(fW):
                for y in range(fH):
                    idx = x + y * F + z * F * fH
                    indices[idx] = frame[y][z]
        pos = (0, 0, 0)

    elif orientation == 'x-':
        size = (F, fH, fW)
        indices = [0] * (F * fH * fW)
        for x in range(F):
            frame = frame_blocks[F - 1 - x]
            for z in range(fW):
                for y in range(fH):
                    idx = x + y * F + z * F * fH
                    indices[idx] = frame[y][z]
        pos = (-F, 0, 0)

    elif orientation == 'y+':
        size = (fW, F, fH)
        indices = [0] * (fW * F * fH)
        for y in range(F):
            frame = frame_blocks[y]
            for z in range(fH):
                for x in range(fW):
                    idx = x + y * fW + z * fW * F
                    indices[idx] = frame[z][x]
        pos = (0, 0, 0)

    elif orientation == 'y-':
        size = (fW, F, fH)
        indices = [0] * (fW * F * fH)
        for y in range(F):
            frame = frame_blocks[F - 1 - y]
            for z in range(fH):
                for x in range(fW):
                    idx = x + y * fW + z * fW * F
                    indices[idx] = frame[z][x]
        pos = (0, -F, 0)

    elif orientation == 'z+':
        size = (fW, fH, F)
        indices = [0] * (fW * fH * F)
        for z in range(F):
            frame = frame_blocks[z]
            for y in range(fH):
                for x in range(fW):
                    idx = x + y * fW + z * fW * fH
                    indices[idx] = frame[y][x]
        pos = (0, 0, 0)

    elif orientation == 'z-':
        size = (fW, fH, F)
        indices = [0] * (fW * fH * F)
        for z in range(F):
            frame = frame_blocks[F - 1 - z]
            for y in range(fH):
                for x in range(fW):
                    idx = x + y * fW + z * fW * fH
                    indices[idx] = frame[y][x]
        pos = (0, 0, -F)

    else:
        raise ValueError(f"未知方向: {orientation}")

    total_blocks = sum(1 for i in indices if i != 0)
    if callback:
        callback(f"非空气块数: {total_blocks}")

    return indices, palette, size, pos

def convert_file(file_path, output_path, target_w, target_h, orientation, first_frame, version,
                 palette_path=None, rotate_angle=0, max_frames=300, callback=None):
    try:
        if callback:
            callback("读取文件...")
        frames = load_frames_from_file(file_path, max_frames)
        if not frames:
            raise RuntimeError("未能提取任何帧")
        if callback:
            callback(f"共 {len(frames)} 帧")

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
            callback("生成投影数据...")
        indices, palette, size, pos = convert_frames_to_litematic(
            frames, target_w, target_h, rotate_angle, orientation, first_frame, version,
            custom_map, callback
        )

        region_data = {
            'size': list(size),
            'position': list(pos),
            'palette': palette,
            'indices': indices,
            'total_blocks': sum(1 for i in indices if i != 0),
        }

        metadata = {
            "Name": os.path.basename(file_path),
            "Author": "GIF/Video Converter",
            "Description": f"{os.path.basename(file_path)} ({orientation})",
            "TimeCreated": int(time.time()),
            "TimeModified": int(time.time()),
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

    except Exception as e:
        if callback:
            callback(f"错误: {e}")
        raise

# ========== 预览窗口（无像素化） ==========
class PreviewWindow:
    def __init__(self, parent, frames, rotate_var, target_w_var, target_h_var):
        self.parent = parent
        self.original_frames = frames
        self.rotate_var = rotate_var
        self.target_w_var = target_w_var
        self.target_h_var = target_h_var
        self.current_index = 0
        self.playing = False
        self.show_original_frame = False

        self.window = tk.Toplevel(parent)
        self.window.title("帧预览 - 原始/缩放对比")
        self.window.geometry("900x800")

        # 控制区域
        control_frame = tk.Frame(self.window)
        control_frame.pack(pady=10, fill=tk.X)

        self.btn_prev = tk.Button(control_frame, text="◀ 上一帧", command=self.prev_frame)
        self.btn_prev.pack(side=tk.LEFT, padx=5)

        self.btn_play = tk.Button(control_frame, text="▶ 播放", command=self.toggle_play)
        self.btn_play.pack(side=tk.LEFT, padx=5)

        self.btn_next = tk.Button(control_frame, text="下一帧 ▶", command=self.next_frame)
        self.btn_next.pack(side=tk.LEFT, padx=5)

        self.lbl_frame = tk.Label(control_frame, text="帧 0 / 0")
        self.lbl_frame.pack(side=tk.LEFT, padx=10)

        # 旋转控制
        rot_frame = tk.Frame(self.window)
        rot_frame.pack(pady=5, fill=tk.X)
        tk.Button(rot_frame, text="↺ 左旋90°", command=lambda: self.adjust_rotate(-90)).pack(side=tk.LEFT, padx=5)
        tk.Button(rot_frame, text="↻ 右旋90°", command=lambda: self.adjust_rotate(90)).pack(side=tk.LEFT, padx=5)
        tk.Button(rot_frame, text="⟲ 重置", command=lambda: self.adjust_rotate(0)).pack(side=tk.LEFT, padx=5)
        self.lbl_rotate = tk.Label(rot_frame, text=f"旋转: {self.rotate_var.get()}°")
        self.lbl_rotate.pack(side=tk.LEFT, padx=10)

        # 显示模式控制
        mode_frame = tk.Frame(self.window)
        mode_frame.pack(pady=5, fill=tk.X)
        self.chk_original = tk.Checkbutton(mode_frame, text="显示原始帧（不缩放）", command=self.toggle_original_frame)
        self.chk_original.pack(side=tk.LEFT, padx=10)

        # 尺寸信息
        self.lbl_size_info = tk.Label(self.window, text="", font=("Arial", 10))
        self.lbl_size_info.pack(pady=2)

        # 图像显示
        self.canvas = tk.Canvas(self.window, bg='gray', width=600, height=450)
        self.canvas.pack(pady=10, expand=True, fill=tk.BOTH)

        # 滑块
        scale_frame = tk.Frame(self.window)
        scale_frame.pack(fill=tk.X, padx=20, pady=5)
        self.slider = tk.Scale(scale_frame, from_=0, to=len(self.original_frames)-1, orient=tk.HORIZONTAL,
                               command=self.slider_changed)
        self.slider.pack(fill=tk.X)

        # 绑定变量变化
        self.rotate_var.trace_add("write", lambda *args: self.update_display())
        self.target_w_var.trace_add("write", lambda *args: self.update_display())
        self.target_h_var.trace_add("write", lambda *args: self.update_display())

        self.update_display()
        self.window.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        self.playing = False
        self.window.destroy()

    def adjust_rotate(self, delta):
        new_val = (self.rotate_var.get() + delta) % 360
        self.rotate_var.set(new_val)

    def toggle_original_frame(self):
        self.show_original_frame = not self.show_original_frame
        self.update_display()

    def slider_changed(self, value):
        self.current_index = int(value)
        self.update_display()

    def get_current_frame(self):
        idx = self.current_index % len(self.original_frames)
        img = self.original_frames[idx].copy()

        if self.show_original_frame:
            mode = "原始"
            size_str = f"{img.width}x{img.height}"
        else:
            tw = self.target_w_var.get()
            th = self.target_h_var.get()
            if tw > 0 and th > 0:
                img = resize_to_target(img, tw, th)
                mode = "缩放"
                size_str = f"{tw}x{th}"
            else:
                mode = "原始"
                size_str = f"{img.width}x{img.height}"

        angle = self.rotate_var.get()
        if angle != 0:
            img = img.rotate(angle, expand=True)

        self.lbl_size_info.config(text=f"显示模式: {mode}  |  尺寸: {size_str}")

        return img

    def update_display(self, *args):
        if not self.original_frames:
            return
        img = self.get_current_frame()
        canvas_w = self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else 600
        canvas_h = self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else 450
        img.thumbnail((canvas_w-20, canvas_h-20), Image.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(canvas_w//2, canvas_h//2, anchor=tk.CENTER, image=self.tk_img)
        self.lbl_frame.config(text=f"帧 {self.current_index+1} / {len(self.original_frames)}")
        self.slider.set(self.current_index)

    def prev_frame(self):
        if self.original_frames:
            self.current_index = (self.current_index - 1) % len(self.original_frames)
            self.update_display()

    def next_frame(self):
        if self.original_frames:
            self.current_index = (self.current_index + 1) % len(self.original_frames)
            self.update_display()

    def toggle_play(self):
        if self.playing:
            self.playing = False
            self.btn_play.config(text="▶ 播放")
        else:
            self.playing = True
            self.btn_play.config(text="⏸ 暂停")
            self.play_loop()

    def play_loop(self):
        if not self.playing:
            return
        self.next_frame()
        self.window.after(200, self.play_loop)

# ========== 主GUI ==========
class Gif2LitematicaAdvancedGUI:
    def __init__(self, root):
        self.root = root
        root.title("GIF/视频 → Litematica 投影 (指定输出尺寸)")
        root.geometry("750x750")
        root.resizable(False, False)

        self.file_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.palette_path = tk.StringVar()
        self.target_w = tk.IntVar(value=64)
        self.target_h = tk.IntVar(value=64)
        self.orientation = tk.StringVar(value="z+")
        self.first_frame = tk.BooleanVar(value=False)
        self.version = tk.StringVar(value="1.20.1")
        self.rotate_angle = tk.IntVar(value=0)
        self.max_frames = tk.IntVar(value=300)

        self.frames_cache = None
        self.preview_window = None

        self.create_widgets()

    def create_widgets(self):
        tk.Label(self.root, text="GIF/视频 → Litematica 投影 (指定输出尺寸)", font=("Arial", 16)).pack(pady=10)

        f1 = tk.Frame(self.root); f1.pack(fill="x", padx=20, pady=2)
        tk.Label(f1, text="输入文件:", width=12).pack(side="left")
        tk.Entry(f1, textvariable=self.file_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f1, text="浏览...", command=self.browse_file).pack(side="right")

        f2 = tk.Frame(self.root); f2.pack(fill="x", padx=20, pady=2)
        tk.Label(f2, text="输出路径:", width=12).pack(side="left")
        tk.Entry(f2, textvariable=self.output_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f2, text="浏览...", command=self.browse_output).pack(side="right")

        f3 = tk.Frame(self.root); f3.pack(fill="x", padx=20, pady=2)
        tk.Label(f3, text="调色板 JSON:", width=12).pack(side="left")
        tk.Entry(f3, textvariable=self.palette_path, width=30).pack(side="left", expand=True, fill="x")
        tk.Button(f3, text="浏览...", command=self.browse_palette).pack(side="right")

        f4 = tk.Frame(self.root); f4.pack(fill="x", padx=20, pady=5)
        tk.Label(f4, text="输出尺寸 (宽x高):").pack(side="left")
        tk.Entry(f4, textvariable=self.target_w, width=6).pack(side="left", padx=5)
        tk.Label(f4, text="x").pack(side="left")
        tk.Entry(f4, textvariable=self.target_h, width=6).pack(side="left", padx=5)
        tk.Label(f4, text="(像素)").pack(side="left", padx=5)

        f5 = tk.Frame(self.root); f5.pack(fill="x", padx=20, pady=5)
        tk.Label(f5, text="旋转角度:").pack(side="left")
        for angle in [0, 90, 180, 270]:
            tk.Radiobutton(f5, text=f"{angle}°", variable=self.rotate_angle, value=angle).pack(side="left", padx=5)

        f6 = tk.Frame(self.root); f6.pack(fill="x", padx=20, pady=5)
        tk.Label(f6, text="方向:").pack(side="left")
        for label, val in [("Z+", "z+"), ("Z-", "z-"), ("Y+", "y+"), ("Y-", "y-"), ("X+", "x+"), ("X-", "x-")]:
            tk.Radiobutton(f6, text=label, variable=self.orientation, value=val).pack(side="left", padx=5)

        f7 = tk.Frame(self.root); f7.pack(fill="x", padx=20, pady=5)
        tk.Checkbutton(f7, text="仅第一帧", variable=self.first_frame).pack(side="left")
        tk.Label(f7, text="最大帧数:").pack(side="left", padx=(10,0))
        tk.Entry(f7, textvariable=self.max_frames, width=6).pack(side="left", padx=5)

        f8 = tk.Frame(self.root); f8.pack(fill="x", padx=20, pady=5)
        tk.Label(f8, text="MC 版本:").pack(side="left")
        tk.Entry(f8, textvariable=self.version, width=10).pack(side="left", padx=5)

        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        self.btn_preview = tk.Button(btn_frame, text="预览帧", command=self.preview_frames, bg="#2196F3", fg="white")
        self.btn_preview.pack(side=tk.LEFT, padx=5)
        self.btn_convert = tk.Button(btn_frame, text="开始转换", command=self.start_conversion, bg="#4CAF50", fg="white")
        self.btn_convert.pack(side=tk.LEFT, padx=5)

        self.log = tk.Text(self.root, height=10, state="disabled")
        self.log.pack(fill="both", expand=True, padx=20, pady=5)

        self.progress = ttk.Progressbar(self.root, mode="indeterminate")
        self.progress.pack(fill="x", padx=20, pady=5)

    def log_msg(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")
        self.root.update()

    def browse_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Media files", "*.gif *.mp4 *.avi *.mov *.mkv *.webm"),
                       ("GIF files", "*.gif"),
                       ("Video files", "*.mp4 *.avi *.mov *.mkv *.webm")]
        )
        if path:
            self.file_path.set(path)
            self.output_path.set(os.path.splitext(path)[0] + ".litematic")
            self.frames_cache = None
            if self.preview_window:
                self.preview_window.on_close()

    def browse_output(self):
        path = filedialog.asksaveasfilename(defaultextension=".litematic",
                                            filetypes=[("Litematic files", "*.litematic")])
        if path:
            self.output_path.set(path)

    def browse_palette(self):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if path:
            self.palette_path.set(path)

    def preview_frames(self):
        path = self.file_path.get().strip()
        if not path:
            messagebox.showerror("错误", "请先选择文件")
            return
        if not os.path.exists(path):
            messagebox.showerror("错误", "文件不存在")
            return

        if self.frames_cache is None:
            try:
                self.log_msg("加载帧...")
                self.frames_cache = load_frames_from_file(path, self.max_frames.get())
                self.log_msg(f"加载了 {len(self.frames_cache)} 帧")
            except Exception as e:
                messagebox.showerror("加载失败", str(e))
                self.log_msg(f"错误: {e}")
                return

        if not self.frames_cache:
            messagebox.showerror("错误", "未能提取任何帧")
            return

        if self.preview_window:
            self.preview_window.on_close()

        self.preview_window = PreviewWindow(self.root, self.frames_cache,
                                            self.rotate_angle,
                                            self.target_w, self.target_h)

    def start_conversion(self):
        path = self.file_path.get().strip()
        if not path:
            messagebox.showerror("错误", "请选择文件")
            return
        if not os.path.exists(path):
            messagebox.showerror("错误", "文件不存在")
            return

        out = self.output_path.get().strip()
        if not out:
            out = os.path.splitext(path)[0] + ".litematic"
            self.output_path.set(out)

        self.btn_convert.config(state="disabled", text="转换中...")
        self.progress.start(10)
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")

        def callback(msg):
            self.root.after(0, self.log_msg, msg)

        def worker():
            try:
                convert_file(
                    file_path=path,
                    output_path=out,
                    target_w=self.target_w.get(),
                    target_h=self.target_h.get(),
                    orientation=self.orientation.get(),
                    first_frame=self.first_frame.get(),
                    version=self.version.get(),
                    palette_path=self.palette_path.get() or None,
                    rotate_angle=self.rotate_angle.get(),
                    max_frames=self.max_frames.get(),
                    callback=callback
                )
                self.root.after(0, lambda: messagebox.showinfo("完成", f"保存至:\n{out}"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("错误", str(e)))
                self.log_msg(f"错误: {e}")
            finally:
                self.root.after(0, self.finish_conversion)

        threading.Thread(target=worker, daemon=True).start()

    def finish_conversion(self):
        self.progress.stop()
        self.btn_convert.config(state="normal", text="开始转换")

# ========== CLI ==========
def main_cli():
    parser = argparse.ArgumentParser(description="GIF/Video to Litematica (指定尺寸)")
    parser.add_argument("file", help="输入文件 (GIF或视频)")
    parser.add_argument("-o", "--output", help="输出 .litematic 路径")
    parser.add_argument("-W", "--width", type=int, default=64, help="输出宽度 (像素)")
    parser.add_argument("-H", "--height", type=int, default=64, help="输出高度 (像素)")
    parser.add_argument("-v", "--version", type=str, default="1.20.1", help="Minecraft版本")
    parser.add_argument("-p", "--palette", help="调色板 JSON")
    parser.add_argument("--orientation", default="z+", choices=["z+","z-","y+","y-","x+","x-"], help="方向")
    parser.add_argument("--first-frame", action="store_true", help="仅第一帧")
    parser.add_argument("--rotate", type=int, default=0, choices=[0,90,180,270], help="旋转角度")
    parser.add_argument("--max-frames", type=int, default=300, help="最大帧数")
    args = parser.parse_args()

    out = args.output or os.path.splitext(args.file)[0] + ".litematic"
    def callback(msg):
        print(msg)
    convert_file(args.file, out, args.width, args.height, args.orientation, args.first_frame,
                 args.version, args.palette, args.rotate, args.max_frames, callback)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main_cli()
    else:
        root = tk.Tk()
        app = Gif2LitematicaAdvancedGUI(root)
        root.mainloop()