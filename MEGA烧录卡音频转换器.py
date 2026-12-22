#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --hidden-import pypinyin --hidden-import pykakasi --hidden-import korean_romanizer --collect-data pykakasi --name "MEGA烧录卡音频转换器" "MEGA烧录卡音频转换器.py"

import os
import subprocess
import sys
import threading
import json
import shutil
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# ==============================================================================
# 环境与路径初始化
# ==============================================================================
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

BIN_DIR = os.path.join(BASE_DIR, "bin")
OUT_DIR = os.path.join(BASE_DIR, "out")
ALBUM_DIR = os.path.join(BASE_DIR, "album")
FFMPEG_CMD = os.path.join(BIN_DIR, "ffmpeg.exe" if os.name == 'nt' else "ffmpeg")

WIN95_BG = "#D4D0C8"
CREATE_NO_WINDOW = 0x08000000 if sys.platform == 'win32' else 0

# ==============================================================================
# GUI 前端引擎
# ==============================================================================
class AudioTranscoderGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MEGA X7/PRO 烧录卡音频批量转码工具")
        self.geometry("850x680")
        self.minsize(800, 650)
        self.configure(bg=WIN95_BG)
        self.tracks = []
        self.setup_ui()
        self.check_dependencies()

    def setup_ui(self):
        self.option_add("*Font", ("SimSun", 9))
        self.option_add("*Background", WIN95_BG)
        top_frame = tk.Frame(self, bg=WIN95_BG, padx=10, pady=10)
        top_frame.pack(fill=tk.BOTH, expand=True)
        
        # --- 左侧：文件列表区 ---
        list_frame = tk.Frame(top_frame, bg=WIN95_BG)
        list_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # 将列表标题独立为实例变量，方便后续动态更新时长显示
        self.lbl_list_title = tk.Label(list_frame, text="待处理音频列表 (可上下移动调整 CUE 顺序):", anchor="w", bg=WIN95_BG)
        self.lbl_list_title.pack(fill=tk.X)
        
        list_box_frame = tk.Frame(list_frame, bd=2, relief=tk.SUNKEN, bg="white")
        list_box_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = tk.Scrollbar(list_box_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox = tk.Listbox(list_box_frame, yscrollcommand=scrollbar.set, bd=0, highlightthickness=0, selectmode=tk.EXTENDED, exportselection=False)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.listbox.yview)
        self.listbox.bind('<<ListboxSelect>>', self.on_track_select)
        
        btn_frame = tk.Frame(list_frame, bg=WIN95_BG, padx=5)
        btn_frame.pack(side=tk.LEFT, fill=tk.Y)
        
        self.btn_add = tk.Button(btn_frame, text=" 添加音频 ", relief=tk.RAISED, command=self.add_tracks)
        self.btn_add.pack(fill=tk.X, pady=(0, 10))

        self.btn_up = tk.Button(btn_frame, text=" 列表上移 ", relief=tk.RAISED, command=self.move_up)
        self.btn_up.pack(fill=tk.X, pady=2)
        
        self.btn_down = tk.Button(btn_frame, text=" 列表下移 ", relief=tk.RAISED, command=self.move_down)
        self.btn_down.pack(fill=tk.X, pady=(0, 10))
        
        self.btn_remove = tk.Button(btn_frame, text=" 移除选中 ", relief=tk.RAISED, command=self.remove_tracks)
        self.btn_remove.pack(fill=tk.X, pady=2)
        
        self.btn_clear = tk.Button(btn_frame, text=" 清空列表 ", relief=tk.RAISED, command=self.clear_tracks)
        self.btn_clear.pack(fill=tk.X, pady=2)
        
        # --- 右侧：转码参数与音频处理区 ---
        edit_frame = tk.LabelFrame(top_frame, text=" 转码参数 (Parameters) ", relief=tk.GROOVE, bd=2, bg=WIN95_BG, padx=10, pady=10)
        edit_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        
        # 输出目录选择
        tk.Label(edit_frame, text="输出目录:").pack(anchor="w", pady=(0, 5))
        self.var_out_mode = tk.StringVar(value="out")
        self.rb_out = tk.Radiobutton(edit_frame, text="脚本所在 out 文件夹", variable=self.var_out_mode, value="out", bg=WIN95_BG)
        self.rb_out.pack(anchor="w")
        self.rb_source = tk.Radiobutton(edit_frame, text="音频文件所在源文件夹", variable=self.var_out_mode, value="source", bg=WIN95_BG)
        self.rb_source.pack(anchor="w")
        
        ttk.Separator(edit_frame, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=10)
        
        # 基础转码参数
        param_frame = tk.Frame(edit_frame, bg=WIN95_BG)
        param_frame.pack(fill=tk.X)
        
        tk.Label(param_frame, text="转换类型:", bg=WIN95_BG).grid(row=0, column=0, sticky="w", pady=5)
        self.var_conv_type = tk.StringVar(value="MEGA X7 WAV")
        self.combo_conv = ttk.Combobox(param_frame, textvariable=self.var_conv_type, values=["MEGA X7 WAV", "MEGA PRO CDDA"], width=14, state="readonly")
        self.combo_conv.grid(row=0, column=1, sticky="w", padx=5)
        self.combo_conv.bind('<<ComboboxSelected>>', self.on_conv_change)
        
        tk.Label(param_frame, text="声道模式:", bg=WIN95_BG).grid(row=1, column=0, sticky="w", pady=5)
        self.var_channel = tk.StringVar(value="同源文件")
        self.combo_ch = ttk.Combobox(param_frame, textvariable=self.var_channel, values=["同源文件", "混合单声道", "单左声道", "单右声道", "立体声"], width=14, state="readonly")
        self.combo_ch.grid(row=1, column=1, sticky="w", padx=5)

        tk.Label(param_frame, text="命名处理:", bg=WIN95_BG).grid(row=2, column=0, sticky="w", pady=5)
        self.var_name_proc = tk.StringVar(value="保持原名")
        self.combo_name_proc = ttk.Combobox(param_frame, textvariable=self.var_name_proc, values=["保持原名", "中文转拼音", "日文转罗马音", "韩文转罗马音"], width=14, state="readonly")
        self.combo_name_proc.grid(row=2, column=1, sticky="w", padx=5)

        ttk.Separator(edit_frame, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=10)

        # 音频处理 (动态切换面板设计)
        tk.Label(edit_frame, text="音频处理 (Audio Processing):", font=("SimSun", 9, "bold"), bg=WIN95_BG).pack(anchor="w", pady=(0, 5))
        
        self.var_normalize = tk.BooleanVar(value=False)
        self.chk_normalize = tk.Checkbutton(edit_frame, text="开启全局自动响度均衡 (LUFS)", variable=self.var_normalize, bg=WIN95_BG, command=self.on_normalize_toggle)
        self.chk_normalize.pack(anchor="w")
        
        # 统一的调节区域
        self.vol_frame = tk.Frame(edit_frame, bg=WIN95_BG)
        self.vol_frame.pack(fill=tk.X, pady=(10, 5))
        
        self.lbl_vol = tk.Label(self.vol_frame, text="当前选中单曲音量增益 (Gain):", bg=WIN95_BG)
        self.lbl_vol.pack(anchor="w")
        
        # 增益滑块 (未勾选时显示)
        self.var_track_gain = tk.DoubleVar(value=1.0)
        self.scale_gain = tk.Scale(self.vol_frame, variable=self.var_track_gain, from_=0.1, to=5.0, resolution=0.1, orient=tk.HORIZONTAL, bg=WIN95_BG, command=self.update_single_gain)
        
        # 响度滑块 (勾选时显示)
        self.var_global_lufs = tk.DoubleVar(value=-14.0) 
        self.scale_lufs = tk.Scale(self.vol_frame, variable=self.var_global_lufs, from_=-24.0, to=-5.0, resolution=0.5, orient=tk.HORIZONTAL, bg=WIN95_BG)
        
        # 批量应用按钮
        self.btn_apply_all = tk.Button(self.vol_frame, text="[将此增益应用到所有曲目]", relief=tk.RAISED, command=self.apply_vol_to_all)
        
        # --- 底部：控制台与操作区 ---
        bottom_frame = tk.Frame(self, bg=WIN95_BG, padx=10)
        bottom_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=(0, 10))
        
        action_frame = tk.Frame(bottom_frame, bg=WIN95_BG)
        action_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(5, 5))
        self.btn_build = tk.Button(action_frame, text="开 始 转 码", font=("SimSun", 10, "bold"), relief=tk.RAISED, bd=3, command=self.start_build, height=2)
        self.btn_build.pack(side=tk.RIGHT, ipadx=30)
        
        console_frame = tk.Frame(bottom_frame, bd=2, relief=tk.SUNKEN)
        console_frame.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=True)
        self.console = scrolledtext.ScrolledText(console_frame, height=10, bg="black", fg="#00FF00", bd=0, font=("Consolas", 9))
        self.console.pack(fill=tk.BOTH, expand=True)
        self.console.tag_config("error", foreground="red")
        self.console.tag_config("warn", foreground="yellow")
        
        self.on_normalize_toggle()

    def log(self, msg, tag=None):
        def _update_ui():
            self.console.insert(tk.END, msg + "\n", tag)
            self.console.see(tk.END)
            self.update_idletasks()
        self.after(0, _update_ui)

    def check_dependencies(self):
        if not os.path.exists(FFMPEG_CMD):
            self.log(f"[!] 致命错误: 找不到 FFmpeg！请确保放置于:\n{FFMPEG_CMD}", "error")
            self.btn_build.config(state=tk.DISABLED)
        else:
            self.log("[*] FFmpeg 核心引擎加载完毕，等待任务...")

    def get_audio_duration(self, file_path):
        """调用 FFmpeg 探测音频时长并返回秒数"""
        try:
            cmd = [FFMPEG_CMD, "-i", file_path]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
            output = res.stderr.decode('utf-8', errors='ignore')
            match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", output)
            if match:
                h, m, s = match.groups()
                return int(h) * 3600 + int(m) * 60 + float(s)
        except Exception:
            pass
        return 0.0

    def on_conv_change(self, event=None):
        """处理转换模式切换时的 UI 联动逻辑与安全拦截"""
        mode = self.var_conv_type.get()
        if mode == "MEGA PRO CDDA":
            modified = False
            
            # 限制1：数量不超过 99
            if len(self.tracks) > 99:
                self.tracks = self.tracks[:99]
                modified = True
                
            # 限制2：总时长不超过 99分58秒 (5998 秒)
            total_dur = 0.0
            valid_count = 0
            for t in self.tracks:
                if total_dur + t.get('duration', 0.0) > 5998.0:
                    break
                total_dur += t.get('duration', 0.0)
                valid_count += 1
                
            if valid_count < len(self.tracks):
                self.tracks = self.tracks[:valid_count]
                modified = True
                
            if modified:
                messagebox.showwarning("限制触发", "当前列表的曲目数量(>99首)或总时长(>99分58秒)已超出 MEGA PRO 模式上限。\n多余的曲目已被自动移除。")
                self.refresh_list()

            self.rb_out.config(text="脚本所在 album 文件夹", state=tk.DISABLED)
            self.rb_source.config(state=tk.DISABLED)
            self.var_out_mode.set("out")
            
            self.var_channel.set("立体声")
            self.combo_ch.config(state=tk.DISABLED)
            
            self.combo_name_proc.config(state="readonly", values=["中文转拼音", "日文转罗马音", "韩文转罗马音"])
            if self.var_name_proc.get() == "保持原名":
                self.var_name_proc.set("中文转拼音")
        else:
            self.rb_out.config(text="脚本所在 out 文件夹", state=tk.NORMAL)
            self.rb_source.config(state=tk.NORMAL)
            
            self.combo_ch.config(state="readonly")
            self.combo_name_proc.config(state="readonly", values=["保持原名", "中文转拼音", "日文转罗马音", "韩文转罗马音"])

    def on_normalize_toggle(self):
        if self.var_normalize.get():
            self.lbl_vol.config(text="目标响度 (LUFS):", fg="blue")
            self.scale_gain.pack_forget()
            self.btn_apply_all.pack_forget()
            self.scale_lufs.pack(fill=tk.X)
        else:
            self.lbl_vol.config(text="当前选中单曲音量增益 (Gain):", fg="black")
            self.scale_lufs.pack_forget()
            self.scale_gain.pack(fill=tk.X)
            self.btn_apply_all.pack(fill=tk.X, pady=(5, 0))
        self.refresh_list()

    def add_tracks(self):
        files = filedialog.askopenfilenames(title="选择音频文件", filetypes=[("音频", "*.mp3 *.wav *.flac *.m4a *.ogg")])
        if not files: return
            
        is_megapro = self.var_conv_type.get() == "MEGA PRO CDDA"
        current_len = len(self.tracks)
        current_dur = sum(t.get('duration', 0.0) for t in self.tracks)
        
        ignored_by_count = False
        ignored_by_dur = False
        
        self.config(cursor="wait")
        self.update()
        
        try:
            for f in files:
                norm_f = os.path.normpath(f)
                orig_name = os.path.basename(norm_f)
                dur = self.get_audio_duration(norm_f)
                
                if is_megapro:
                    if current_len >= 99:
                        ignored_by_count = True
                        break
                    if current_dur + dur > 5998.0:
                        ignored_by_dur = True
                        break
                
                self.tracks.append({
                    'path': norm_f, 
                    'name': orig_name, 
                    'gain': 1.0, 
                    'show_vol': False,
                    'duration': dur
                })
                current_len += 1
                current_dur += dur
        finally:
            self.config(cursor="")
            
        if ignored_by_count:
            messagebox.showwarning("数量超限", "MEGA PRO 模式最多支持 99 首音频，后续音频已被忽略！")
        elif ignored_by_dur:
            messagebox.showwarning("时长超限", "MEGA PRO 模式总时长不可超过 99分58秒，后续音频已被忽略！")
            
        self.refresh_list()

    def move_up(self):
        sel = self.listbox.curselection()
        if not sel: return
        idx = sel[0]
        if idx > 0:
            self.tracks[idx], self.tracks[idx-1] = self.tracks[idx-1], self.tracks[idx]
            self.refresh_list()
            self.listbox.selection_set(idx-1)
            self.listbox.activate(idx-1)
            self.listbox.see(idx-1)

    def move_down(self):
        sel = self.listbox.curselection()
        if not sel: return
        idx = sel[0]
        if idx < len(self.tracks) - 1:
            self.tracks[idx], self.tracks[idx+1] = self.tracks[idx+1], self.tracks[idx]
            self.refresh_list()
            self.listbox.selection_set(idx+1)
            self.listbox.activate(idx+1)
            self.listbox.see(idx+1)

    def refresh_list(self):
        self.listbox.delete(0, tk.END)
        is_lufs_mode = self.var_normalize.get()
        
        total_dur = 0.0
        
        for i, t in enumerate(self.tracks):
            dur = t.get('duration', 0.0)
            total_dur += dur
            
            m = int(dur // 60)
            s = int(dur % 60)
            dur_str = f"{m:02d}:{s:02d}"
            
            base_text = f"{i+1:02d}. {t['name']} [{dur_str}]"
            if is_lufs_mode:
                base_text += " [LUFS 自动均衡模式]"
            elif t.get('show_vol', False):
                base_text += f" [手动增益: {t.get('gain', 1.0):.1f}x]"
            self.listbox.insert(tk.END, base_text)
            
        # 实时更新标题栏中的总时长统计
        total_m = int(total_dur // 60)
        total_s = int(total_dur % 60)
        self.lbl_list_title.config(text=f"待处理音频列表 (可上下移动) | 总时长: {total_m:02d}:{total_s:02d}")

    def on_track_select(self, event):
        sel = self.listbox.curselection()
        if len(sel) == 1:
            idx = sel[0]
            t = self.tracks[idx]
            self.var_track_gain.set(t.get('gain', 1.0))

    def update_single_gain(self, _=None):
        if self.var_normalize.get(): return
        sel = self.listbox.curselection()
        if len(sel) == 1:
            idx = sel[0]
            self.tracks[idx]['gain'] = float(self.var_track_gain.get())
            self.tracks[idx]['show_vol'] = True
            self.refresh_list()
            self.listbox.selection_set(idx)

    def apply_vol_to_all(self):
        if not self.tracks: return
        gain_val = self.var_track_gain.get()
        for t in self.tracks:
            t['gain'] = gain_val
            t['show_vol'] = True 
        self.log(f"[*] 批量同步完成 (单曲手动 Gain: {gain_val}x)")
        self.refresh_list()

    def remove_tracks(self):
        sel = self.listbox.curselection()
        if not sel: return
        first_idx = sel[0]
        for idx in sorted(sel, reverse=True): 
            self.tracks.pop(idx)
        self.refresh_list()
        
        if self.tracks:
            new_idx = min(first_idx, len(self.tracks) - 1)
            self.listbox.selection_set(new_idx)
            self.listbox.activate(new_idx)
            self.listbox.see(new_idx)
            t = self.tracks[new_idx]
            self.var_track_gain.set(t.get('gain', 1.0))

    def clear_tracks(self):
        self.tracks.clear()
        self.refresh_list()

    def set_ui_state(self, state):
        buttons = [self.btn_add, self.btn_remove, self.btn_clear, self.btn_build, self.btn_apply_all, self.btn_up, self.btn_down]
        for btn in buttons: btn.config(state=state)
        self.listbox.config(state=state)
        self.chk_normalize.config(state=state)
        self.combo_conv.config(state="readonly" if state == tk.NORMAL else "disabled")
        
        if state == tk.DISABLED:
            self.combo_ch.config(state="disabled")
            self.combo_name_proc.config(state="disabled")
            self.scale_gain.config(state=tk.DISABLED)
            self.scale_lufs.config(state=tk.DISABLED)
            self.rb_out.config(state=tk.DISABLED)
            self.rb_source.config(state=tk.DISABLED)
        else:
            self.combo_name_proc.config(state="readonly") 
            self.on_conv_change() 
            if self.var_normalize.get():
                self.scale_lufs.config(state=tk.NORMAL)
            else:
                self.scale_gain.config(state=tk.NORMAL)

    def process_filename(self, text, mode):
        """处理文件名中日韩混排到罗马音/拼音的转换 (分块隔离法)"""
        if mode == "保持原名":
            return text
            
        try:
            import unicodedata
            
            text = unicodedata.normalize('NFKC', text)
            from pypinyin import pinyin, Style
            import pykakasi
            from korean_romanizer.romanizer import Romanizer
            
            kks = pykakasi.kakasi()
            
            def trans_zh(t):
                if not t.strip(): return t
                py_list = pinyin(t, style=Style.NORMAL)
                return " ".join([str(item[0]) for item in py_list])
                
            def trans_ja(t):
                if not t.strip(): return t
                result = kks.convert(t)
                return " ".join([item['hepburn'] for item in result])
                
            def trans_ko(t):
                if not t.strip(): return t
                return Romanizer(t).romanize()

            cjk_pattern = re.compile(r'([\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff\uac00-\ud7af]+)')
            chunks = cjk_pattern.split(text)
            processed_chunks = []
            
            for chunk in chunks:
                if not chunk: continue
                if cjk_pattern.match(chunk):
                    if mode == "中文转拼音":
                        c = trans_ko(trans_ja(trans_zh(chunk)))
                    elif mode == "日文转罗马音":
                        c = trans_ko(trans_zh(trans_ja(chunk)))
                    elif mode == "韩文转罗马音":
                        c = trans_zh(trans_ja(trans_ko(chunk)))
                    c = re.sub(r'\s+', ' ', c).strip().title()
                    processed_chunks.append(c)
                else:
                    processed_chunks.append(chunk)

            final_name = "".join(processed_chunks)
            
            # 汇编防爆安全过滤
            final_name = re.sub(r"[^a-zA-Z0-9\s\-_()[\]{}!#$%&'+,.;=@\^`~]", '', final_name)
            
            return final_name
            
        except ImportError:
            return "ERROR_MISSING_LIB"
            
        return text

    def start_build(self):
        if not self.tracks:
            messagebox.showinfo("提示", "未添加任何音频！")
            return
            
        name_proc_mode = self.var_name_proc.get()
        if name_proc_mode != "保持原名":
            test_res = self.process_filename("test", name_proc_mode)
            if test_res == "ERROR_MISSING_LIB":
                messagebox.showerror("缺少依赖环境", 
                                     "当前选择的命名处理模式需要额外的 NLP 库支持。\n\n"
                                     "如果您是运行 Python 源码，请在终端执行：\n"
                                     "pip install pypinyin pykakasi korean_romanizer\n\n"
                                     "如果您是打包为 EXE，请在打包命令中添加：\n"
                                     "--hidden-import 强制引入库，并加上 --collect-data pykakasi")
                return
                
        # 转码前做最后一次硬性安检
        if self.var_conv_type.get() == "MEGA PRO CDDA":
            if len(self.tracks) > 99:
                messagebox.showerror("错误", "MEGA PRO 模式最多支持 99 首音频！")
                return
            if sum(t.get('duration', 0.0) for t in self.tracks) > 5998.0:
                messagebox.showerror("错误", "MEGA PRO 模式总时长不可超过 99分58秒！")
                return

        self.set_ui_state(tk.DISABLED)
        self.console.delete(1.0, tk.END)
        threading.Thread(target=self.process_audio, daemon=True).start()

    def process_audio(self):
        try:
            normalize_enabled = self.var_normalize.get()
            global_lufs = self.var_global_lufs.get()
            
            conv_selection = self.var_conv_type.get()
            is_megapro = (conv_selection == "MEGA PRO CDDA")
            
            sr = "44100" if is_megapro else "22050"
            c_a = "pcm_s16le" if is_megapro else "pcm_u8"
            
            ch_mode = self.var_channel.get()
            out_mode = self.var_out_mode.get()
            name_proc_mode = self.var_name_proc.get()
            
            if is_megapro:
                target_root = ALBUM_DIR
                if not os.path.exists(target_root):
                    os.makedirs(target_root)
                else:
                    self.log("[*] 正在清空 album 文件夹历史数据...")
                    for filename in os.listdir(target_root):
                        file_path = os.path.join(target_root, filename)
                        try:
                            if os.path.isfile(file_path) or os.path.islink(file_path):
                                os.unlink(file_path)
                            elif os.path.isdir(file_path):
                                shutil.rmtree(file_path)
                        except Exception as e:
                            self.log(f"  [!] 清除文件失败 {filename}: {e}", "warn")
            else:
                target_root = OUT_DIR if out_mode == "out" else None
                if out_mode == "out" and not os.path.exists(target_root):
                    os.makedirs(target_root)

            af_base = []
            ac_arg = "2" if is_megapro else None 

            if not is_megapro:
                if ch_mode == "混合单声道": ac_arg = "1"
                elif ch_mode == "单左声道": af_base.append("pan=mono|c0=FL"); ac_arg = "1"
                elif ch_mode == "单右声道": af_base.append("pan=mono|c0=FR"); ac_arg = "1"
                elif ch_mode == "立体声": ac_arg = "2"
                
            self.log(f"[+] 开始批量转换 ({c_a} {sr}Hz {'立体声' if is_megapro else ch_mode}) ...")
            
            cue_lines = []

            for index, t in enumerate(self.tracks):
                track_num = index + 1
                input_file = t['path']
                
                orig_base_name = os.path.splitext(os.path.basename(input_file))[0]
                base_name = self.process_filename(orig_base_name, name_proc_mode)
                
                if is_megapro:
                    out_name = f"{track_num:02d}.{base_name}.wav"
                    target_dir = target_root
                else:
                    out_name = f"{base_name}.wav"
                    target_dir = target_root if target_root else os.path.dirname(input_file)
                    
                out_file = os.path.join(target_dir, out_name)

                if is_megapro:
                    cue_lines.append(f'FILE "{out_name}" WAVE')
                    cue_lines.append(f'  TRACK {track_num:02d} AUDIO')
                    cue_lines.append(f'    INDEX 01 00:00:00')

                if not is_megapro and os.path.abspath(input_file) == os.path.abspath(out_file):
                    out_name = f"{base_name}_转码.wav"
                    out_file = os.path.join(target_dir, out_name)

                if normalize_enabled:
                    self.log(f"  -> [{track_num:02d}] 扫描响度: {t['name']}")
                    pass1_filters = af_base + [f"loudnorm=I={global_lufs}:TP=-1.0:LRA=11:print_format=json"]
                    pass1_cmd = [FFMPEG_CMD, "-y", "-i", input_file, "-filter:a", ",".join(pass1_filters), "-f", "null", "-"]
                    res = subprocess.run(pass1_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
                    
                    try:
                        stderr_text = res.stderr.decode('utf-8', errors='ignore')
                        json_start = stderr_text.rfind("{")
                        json_end = stderr_text.rfind("}") + 1
                        if json_start == -1: raise ValueError("未找到数据")
                        stats = json.loads(stderr_text[json_start:json_end])
                        
                        loudnorm_filter = (
                            f"loudnorm=I={global_lufs}:TP=-1.0:LRA=11:"
                            f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
                            f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
                            f"offset={stats['target_offset']}"
                        )
                        final_filters = af_base + [loudnorm_filter]
                        
                        # 强行去除可能导致底层硬件读取崩溃的 tag 与元数据，保证 PCM 极简结构
                        final_cmd = [FFMPEG_CMD, "-y", "-i", input_file, "-filter:a", ",".join(final_filters)]
                        if ac_arg: final_cmd.extend(["-ac", ac_arg])
                        final_cmd.extend(["-map_metadata", "-1", "-fflags", "+bitexact", "-ar", sr, "-c:a", c_a, "-f", "wav", out_file])
                        
                    except Exception as e:
                        self.log(f"  [!] 扫描失败，降级处理: {e}", "warn")
                        fallback_filters = af_base + [f"loudnorm=I={global_lufs}:TP=-1.0:LRA=11"]
                        
                        # 同上安全策略
                        final_cmd = [FFMPEG_CMD, "-y", "-i", input_file, "-filter:a", ",".join(fallback_filters)]
                        if ac_arg: final_cmd.extend(["-ac", ac_arg])
                        final_cmd.extend(["-map_metadata", "-1", "-fflags", "+bitexact", "-ar", sr, "-c:a", c_a, "-f", "wav", out_file])
                else:
                    gain = t.get('gain', 1.0)
                    self.log(f"  -> [{track_num:02d}] 转换中 (Gain: {gain}x): {t['name']}")
                    non_norm_af = af_base.copy()
                    if gain != 1.0: non_norm_af.append(f"volume={gain}")
                    
                    final_cmd = [FFMPEG_CMD, "-y", "-i", input_file]
                    if non_norm_af: final_cmd.extend(["-filter:a", ",".join(non_norm_af)])
                    if ac_arg: final_cmd.extend(["-ac", ac_arg])
                    
                    # 强行去除可能导致底层硬件读取崩溃的 tag 与元数据，保证 PCM 极简结构
                    final_cmd.extend(["-map_metadata", "-1", "-fflags", "+bitexact", "-ar", sr, "-c:a", c_a, "-f", "wav", out_file])

                subprocess.run(final_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)

            if is_megapro and cue_lines:
                cue_path = os.path.join(target_root, "00.album.cue")
                try:
                    with open(cue_path, "w", encoding="utf-8") as f:
                        f.write("\n".join(cue_lines))
                    self.log(f"\n[*] 成功生成 CDDA 索引文件: 00.album.cue")
                except Exception as e:
                    self.log(f"\n[!] CUE 索引文件生成失败: {e}", "error")

            self.log("[*] 队列中所有任务处理完毕！\n")
            
        except Exception as e:
            self.log(f"[!] 发生异常: {e}", "error")
        finally:
            self.after(0, lambda: self.set_ui_state(tk.NORMAL))

if __name__ == "__main__":
    app = AudioTranscoderGUI()
    app.mainloop()