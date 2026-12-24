# -*- coding: utf-8 -*-
"""街头对决 Street Duel —— 从 PyInstaller 成品反编译还原的二次开发基线。

说明：
- 本文件依据内嵌主模块字节码（Python 3.13）与反汇编重新搭建；
- 联机协议、常量、角色表、按键映射、输入/战斗主流程、AI 决策已按字节码还原；
- 菜单/选角/难度/房间/对局/结算界面、场景与人形绘制、HUD、特效投射物均已实现；
- 仍需真人/双机实测：双人同屏手感、局域网联机连通性、AI 平衡、打包表现。
- 运行前请先安装依赖：``pip install pygame``。
"""

import os
import sys
import copy
import math
import random
import json
import socket
import array
import time

import pygame

# ---------------------------------------------------------------------------
# 全局常量（按字节码 co_consts / 顶层赋值核实）
# ---------------------------------------------------------------------------
W, H = 960, 540
GROUND = 458
GRAV = 2400
ROUND_TIME = 60
ROUNDS = 2
ENERGY_MAX = 80
ENERGY_REG = 5
ENERGY_HIT = 5
ENERGY_BLOCK = 3
SKILL_ENERGY_COST = 25     # 技能（skill）统一能量消耗阈值；角色表 energy 字段与此对齐

RED = (255, 77, 77)
CYAN = (77, 210, 255)
GOLD = (255, 194, 77)
P1C = RED
P2C = CYAN
PORT_BASE = 34567
NET_TIMEOUT = 5.0          # 联机心跳超时（秒）：超过未收到对端消息判定断线
NET_CONNECT_TIMEOUT = 4.0  # 客人连接套接字超时（秒）
NET_PORT_SCAN = 10         # 房主从 PORT_BASE 起依次尝试绑定的端口数
NET_RECV_BUF = 65536       # 单次套接字接收缓冲上限（字节）
NET_MAX_BUF = 1 << 20      # 累积待解析缓冲上限（1MB）：超限判定对端恶意，断开防内存膨胀
FRAME_RATE = 60            # 主循环帧率（fps），缓冲/帧段折算秒用
LOOPBACK_IP = '127.0.0.1'  # 无可识别局域网地址时的回环兜底
PROBE_ADDR = ('8.8.8.8', 80)  # UDP 探测本机出口地址用的外部地址（不建连，仅取本地网卡）
IP_PREFIX_HINT = '192.168.'  # 联机 IP 输入框默认前缀
IP_MAX_LEN = 15             # 合法 IPv4 最长长度（xxx.xxx.xxx.xxx）
IP_CHARS = set('0123456789.')  # IP 输入允许字符白名单
SPAWN_X = (220, 740)       # 双方出生点水平坐标（P1 / P2）

APP_VERSION = '1.2.1'
APP_VERSION_CODE = 4
APP_PACKAGE = 'com.street.duel'

SR = 44100
_mixer_ok = False

# ---------------------------------------------------------------------------
# 可调机制参数（外置集中配置；调平衡改这里，不动战斗逻辑）
# ---------------------------------------------------------------------------
CONFIG = {
    'input_buffer_frames': 5,   # 预输入缓冲帧数（60fps），提前按下的招式在此窗口内保留
    'cancel_window': 0.14,      # 普攻后开放取消接技能/必杀的剩余时间窗口（秒）
    'hitstop': 0.045,           # 命中顿帧（秒），命中瞬间双方动作暂停
    'guard_gauge_max': 100.0,   # 防御值上限
    'guard_hit_cost': 9.0,      # 单次格挡消耗防御值
    'guard_block_recover': 14.0,  # 站立每秒防御值回复
    'guard_break_stun': 0.7,    # 破防硬直（秒）
    'juggle_max': 3,            # 同一浮空目标可被空中追打的段数上限
    'down_stun': 0.4,           # 浮空被击落后倒地硬直（秒）
    'throw_range': 56.0,         # 近身投技距离
    'throw_dmg': 12,            # 投技伤害（无视格挡）
    'throw_stun': 0.5,          # 投技硬直（秒）
    'throw_tech_window': 0.35,  # 拆投指令保持窗口（秒）：覆盖投技突进/主动帧区间，期间可拆投
    'tech_roll_window': 0.30,   # 浮空/倒地受身输入窗口（秒）：窗口内按跳可受身快速起身
    'tech_stun_save': 0.6,      # 受身成功后剩余硬直比例（相对倒地/受击硬直）
    'perfect_guard_window': 0.18,  # 完美格挡窗口：进入防守后该秒数内被打即完美格挡
    'perfect_guard_dmg': 0.15,  # 完美格挡剩余伤害比例
    'perfect_guard_stun': 0.22,  # 完美格挡后攻击者附加硬直（秒）
    'ai_react_frames': (3, 8),  # AI 反应延迟帧区间（随难度收敛）
    'wall_bounce': 0.35,        # 贴边反弹保留的水平速度比例（0=钳死，1=原速弹回）
    'motion_window': 0.5,       # 复合指令方向轨迹有效时长（秒）
    'simple_motion': True,      # True=一键简化（方向指令不强制）；False=需 →↓↘ 复合指令
    'mute': False,              # 全局静音开关
    'volume': 0.8,             # D4 主音量档位（0~1），影响全部合成音效与 BGM
    'bgm_menu': True,          # 菜单/选角是否播放 BGM 段落
    'bgm_fight': True,         # 对局是否播放 BGM 段落
    'net_input_delay': 2,      # C1 固定输入延迟帧：远端输入缓冲 N 帧后再执行（delay-based netcode）
    'net_heartbeat': 1.0,       # C4 心跳帧间隔（秒）：空闲时周期性发心跳保活
    'rollback_snapshots': 12,   # C2 回滚预留：本地保留的状态快照帧数（无对端环境下为桩位）
    'max_fall': 1500.0,         # 最大下落速度（像素/秒）
    'body_push_range': 46.0,    # 近身推挤水平触发距离（像素）
    'body_push_y': 90.0,        # 近身推挤同高度差阈值（像素）
    'combo_window': 1.4,        # 连段计时窗口（秒）：超时清空连击数与累计伤害
    'juggle_up': 420.0,         # 大招/投技命中浮空上抛速度
    'juggle_up_blocked': 120.0, # 已达空中追打段数上限时的受限浮空速度
    'juggle_light_up': 260.0,   # 普通重击（击退偏高）命中浮空速度
    'juggle_light_min_kb': 200,  # 判定普通攻击是否给浮空的击退阈值
    'tech_launch_vy': -260.0,    # 受身（hit）离地速度
    'tech_stand_vy': -300.0,     # 倒地受身起身离地速度
    'trail_hp_decay': 36.0,      # 残影血条衰减速率（每秒掉多少血）
    'dash_decay': 0.9,           # 突进速度每帧衰减系数
    'energy_reg_combat': 0.2,    # 站立/战斗状态下能量回复相对待机回复的倍率
    'energy_super_hit': 0.5,      # 大招/投技命中攻击者获得能量相对单次命中的倍率
    'energy_defender_hit': 0.6,  # 受击方获得能量相对单次命中的倍率
    'block_dmg_scale': 0.35,      # 普通格挡后剩余伤害比例（非完美格挡）
    'def_buff_dmg_scale': 0.5,    # 防御增益激活时受到伤害的减免比例
    'perfect_guard_push': 220.0,  # 完美格挡时攻击者被弹开的水平速度
    'perfect_guard_energy': 6.0,  # 完美格挡方获得能量
    'block_def_push_scale': 0.3,  # 普通格挡时受击方击退保留比例
    'block_atk_push': 150.0,      # 普通格挡时攻击者反推水平速度
    'break_def_push_scale': 0.6,  # 破防时受击方击退保留比例
    # physics / energy 嵌套段映射到这里（config.json 可改）
    'gravity': 2400.0,           # 重力加速度（像素/秒²）
    'energy_max': 80.0,          # 能量上限
    'energy_reg': 5.0,           # 待机能量回复（每秒）
    'energy_hit': 5.0,           # 命中获得能量
    'energy_block': 3.0,         # 格挡获得能量
}

# 数值键安全下限（防止配置被改成 0/负数导致除零或物理崩坏）
_NUMERIC_MIN = {
    'guard_gauge_max': 1.0, 'max_fall': 1.0, 'throw_range': 1.0,
    'throw_dmg': 1, 'juggle_light_min_kb': 0, 'gravity': 100.0,
    'energy_max': 1.0, 'energy_reg': 0.0, 'energy_hit': 0.0,
    'energy_block': 0.0, 'net_input_delay': 0, 'rollback_snapshots': 0,
}


def _num_coerce(k, v, default):
    """按默认类型收敛配置数值：非数值回退默认；仅在白名单键内按下限钳制。"""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if k in _NUMERIC_MIN:
        x = max(x, _NUMERIC_MIN[k])
    if isinstance(default, int) and not isinstance(default, bool):
        return int(round(x))
    return x


def _load_external_config():
    """读取同目录 config.json 覆盖默认 CONFIG；文件缺失/损坏/非法值回退默认，不阻断启动。"""
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
    try:
        if os.path.isfile(cfg_path):
            with open(cfg_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                physics = data.get('physics') if isinstance(data.get('physics'), dict) else {}
                energy = data.get('energy') if isinstance(data.get('energy'), dict) else {}
                nested = {
                    'gravity': physics.get('gravity'),
                    'max_fall': physics.get('max_fall'),
                    'energy_max': energy.get('max'),
                    'energy_reg': energy.get('reg'),
                    'energy_hit': energy.get('hit'),
                    'energy_block': energy.get('block'),
                }
                for k, v in nested.items():
                    if v is not None and k in CONFIG:
                        CONFIG[k] = _num_coerce(k, v, CONFIG[k])
                for k, v in data.items():
                    if k in ('physics', 'energy') or k not in CONFIG:
                        continue
                    if k == 'ai_react_frames' and isinstance(v, list):
                        CONFIG[k] = tuple(v)
                    elif isinstance(CONFIG[k], bool):
                        CONFIG[k] = bool(v)
                    elif isinstance(CONFIG[k], (int, float)):
                        CONFIG[k] = _num_coerce(k, v, CONFIG[k])
                    else:
                        CONFIG[k] = v
    except Exception:
        # 配置损坏不影响游戏启动，保留默认值
        pass


_load_external_config()

# 物理/能量常量与外置配置对齐，下游继续引用常量名
GRAV = CONFIG['gravity']
ENERGY_MAX = CONFIG['energy_max']
ENERGY_REG = CONFIG['energy_reg']
ENERGY_HIT = CONFIG['energy_hit']
ENERGY_BLOCK = CONFIG['energy_block']


# ---------------------------------------------------------------------------
# 基础数学工具（按反汇编核实）
# ---------------------------------------------------------------------------
def _warn(msg):
    """兜底路径留痕：写到 stderr，不中断主循环。"""
    try:
        sys.stderr.write('[street-duel] %s\n' % msg)
    except Exception:
        pass


def clamp(v, a, b):
    if v < a:
        return a
    if v > b:
        return b
    return v


# C3 确定性：跨端状态/位移统一定点取整，避免二进制浮点差异累积漂移。
# 位置 0.1 像素、血量/能量/防御值 0.1、计时 0.01；判定数值在 deal_hit 内已是整数伤害。
def fx(v, digits=1):
    return round(float(v), digits)


def fx2(v):
    return round(float(v), 2)


# ---------------------------------------------------------------------------
# 联机安全：远端消息白名单与字段收敛，避免畸形/恶意对端触发崩溃或越界状态
# ---------------------------------------------------------------------------
# 各状态下允许出现的消息类型（拒绝未知/越权指令）
NET_MSG_TYPES = {
    'room': ('join', 'quit'),
    'select': ('pick', 'start', 'toselect', 'quit'),
    'fight': ('in', 'state', 'quit'),
    'end': ('start', 'toselect', 'quit'),
}
# 输入掩码有效位（左/右/跳/防/攻/技/大/下）
NET_INPUT_MASK_BITS = 0xFF


def net_message(m, allowed):
    """校验远端消息为 dict 且类型在白名单内；不合法返回 None。"""
    if not isinstance(m, dict):
        return None
    t = m.get('t')
    if not isinstance(t, str) or t not in allowed:
        return None
    return m


def safe_pick_id(raw, fallback=0):
    """把远端选角 ID 收敛到合法角色下标，非法值回退默认。"""
    try:
        idx = int(raw)
    except (TypeError, ValueError):
        return fallback
    if 0 <= idx < len(ORDER):
        return idx
    return fallback


def safe_pick_key(raw, fallback='rex'):
    """把远端选角角色键收敛到角色表，非法值回退默认。"""
    if isinstance(raw, str) and raw in FIGHTERS:
        return raw
    return fallback


def safe_mask(raw):
    """把远端输入掩码收敛到有效位范围内。"""
    try:
        return int(raw) & NET_INPUT_MASK_BITS
    except (TypeError, ValueError):
        return 0


def safe_state_num(v, lo, hi, default=0.0):
    """远端状态数值边界钳制：非数值回退默认，越界截断到 [lo, hi]。"""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x



def clamp_wall(f, margin=78):
    """版边：超出边界钳回，并把水平速度按反弹系数反向，避免角色贴墙滑行/穿墙。"""
    lo, hi = margin, W - margin
    bounced = False
    if f.x <= lo:
        f.x = lo
        if f.vx < 0:
            f.vx = -f.vx * CONFIG.get('wall_bounce', 0.35)
            bounced = True
    elif f.x >= hi:
        f.x = hi
        if f.vx > 0:
            f.vx = -f.vx * CONFIG.get('wall_bounce', 0.35)
            bounced = True
    return bounced


def record_dir_input(f, inp, dt):
    """记录最近方向轨迹，供复合指令（→↓↘ + 按键）识别；轨迹在指令窗口内有效。"""
    if inp.get('down'):
        sym = 'D'
    elif inp.get('right'):
        sym = 'R'
    elif inp.get('left'):
        sym = 'L'
    else:
        sym = ''
    if f.dir_buf_t > 0:
        f.dir_buf_t -= dt
    else:
        f.dir_buf = []
    # 去重相邻同向，保留最后一个方向边沿
    if not f.dir_buf or f.dir_buf[-1] != sym:
        f.dir_buf.append(sym)
    if len(f.dir_buf) > 6:
        f.dir_buf = f.dir_buf[-6:]
    f.dir_buf_t = CONFIG.get('motion_window', 0.5)


def motion_has_qcf(f):
    """识别前向四分之一圆（→↓↘，按角色朝向换算方向键）。

    轨迹相对角色朝向：前向记 F、后向记 B、下记 D；序列出现 F→D→F 即命中。
    一键简化模式下直接返回 True，等价于单键触发。
    """
    if CONFIG.get('simple_motion', True):
        return True
    forward = 'R' if f.dir >= 0 else 'L'
    back = 'L' if f.dir >= 0 else 'R'
    rel = []
    for s in f.dir_buf:
        if s == forward:
            rel.append('F')
        elif s == back:
            rel.append('B')
        elif s == 'D':
            rel.append('D')
        else:
            rel.append('.')
    seq = ''.join(rel)
    return ('FD.F' in seq) or ('FD' in seq and 'F' in seq.split('FD', 1)[1])


def lerp(a, b, t):
    return a + (b - a) * t


def ease(t):
    if t < 0:
        t = 0.0
    if t > 1:
        t = 1.0
    return t * t * (3 - 2 * t)


def rnd(a, b):
    return a + random.random() * (b - a)


def centerx(img):
    return W / 2 - img.get_width() / 2


def circle_points(cx, cy, r, n):
    pts = []
    for i in range(n):
        pts.append((
            cx + r * math.cos(2 * math.pi * i / n),
            cy + r * math.sin(2 * math.pi * i / n),
        ))
    return pts


def quad_points(p0, p1, p2, n=10):
    """二次贝塞尔曲线采样点（按 quad_points 反汇编还原）。"""
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def lan_ips():
    """枚举本机局域网可达 IP（排除 127.0.0.1 之外的回环）。"""
    out = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip:
                continue
            if ip.startswith(LOOPBACK_IP[:4]):
                continue
            if ip in out:
                continue
            out.append(ip)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(PROBE_ADDR)
        ip = s.getsockname()[0]
        if ip not in out:
            out.append(ip)
        s.close()
    except Exception:
        pass
    if not out:
        out.append(LOOPBACK_IP)
    return out


# ---------------------------------------------------------------------------
# 简易音效合成（synth / synth_noise / synth_bgm，按反汇编还原）
# ---------------------------------------------------------------------------
def synth(f0, f1, dur, vol, wave='square'):
    """合成一段 16bit 单声道 PCM bytes。"""
    n = int(SR * dur)
    arr = array.array('h')
    for i in range(n):
        t = i / SR
        freq = f0 + (f1 - f0) * (i / n)
        ph = (t * freq + 1.0) % 1.0
        if wave == 'square':
            v = 1.0 if ph < 0.5 else -1.0
        elif wave == 'sine':
            v = math.sin(ph * 2 * math.pi)
        elif wave == 'saw':
            v = 2 * ph - 1
        elif wave == 'tri':
            v = 1 - 4 * abs(ph - 0.5) / 1.0
        else:
            v = 0.0
        env = 1.0 - i / n
        arr.append(int(v * vol * env * 32767))
    return arr.tobytes()


def synth_noise(dur, vol, lowpass=True):
    n = int(SR * dur)
    arr = array.array('h')
    for i in range(n):
        env = 1.0 - i / n
        arr.append(int((random.random() * 2 - 1) * vol * env * 32767))
    return arr.tobytes()


def synth_bgm():
    """合成低音贝斯 + 鼓点循环（32 步 × 0.24s）。"""
    step = 0.24
    total = int(SR * step * 32)
    data = [0.0] * total
    midi = [
        [55, 55, 62, 55, 55, 55, 59, 55],
        [41, 41, 48, 41, 41, 41, 43, 41],
        [43, 43, 50, 43, 43, 43, 48, 43],
        [48, 48, 55, 48, 48, 48, 52, 48],
    ]

    def mhz(m):
        return 440.0 * 2 ** ((m - 69) / 12)

    def add(pos, wave, freq, dur, vol):
        n = int(SR * dur)
        for i in range(min(n, total - int(pos))):
            t = i / SR
            ph = (t * freq + 1.0) % 1.0
            if wave == 'tri':
                v = 1 - 4 * abs(ph - 0.5)
            elif wave == 'sine':
                v = math.sin(ph * 2 * math.pi)
            else:
                v = 2 * ph - 1
            env = 1.0 - i / n
            idx = int(pos) + i
            if 0 <= idx < total:
                data[idx] += v * env * vol

    def add_noise(pos, dur, vol):
        n = int(SR * dur)
        for i in range(min(n, total - int(pos))):
            env = 1.0 - i / n
            idx = int(pos) + i
            if 0 <= idx < total:
                data[idx] += (random.random() * 2 - 1) * env * vol

    for i in range(32):
        t0 = i * step
        s = i % 8
        bar = i // 8
        if s in (0, 4):
            add(t0, 'sine', 110, 0.13, 0.3)
            add_noise(t0, 0.04, 0.08)
        if s in (2, 6):
            add_noise(t0, 0.06, 0.06)
        if s == 0:
            add_noise(t0, 0.02, 0.025)
        add(t0, 'tri', mhz(midi[bar][s] * 2), 0.19, 0.1)

    arr = array.array('h')
    for v in data:
        arr.append(int(clamp(v, -1, 1) * 32767))
    return arr.tobytes()


# ---------------------------------------------------------------------------
# 音效播放器（Sfx，按反汇编还原；缺失音效静默兜底）
# ---------------------------------------------------------------------------
class Sfx:
    def __init__(self):
        self.ok = True
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.pre_init(SR, -16, 1, 512)
            self.ok = True
            self._make_all()
        except Exception:
            self.ok = False

    def _mk(self, buf, vol=1.0):
        try:
            snd = pygame.mixer.Sound(buffer=buf)
            snd.set_volume(vol * CONFIG.get('volume', 0.8))
            return snd
        except Exception:
            return None

    def set_volume(self, vol):
        """D4 全局音量档位：0~1，实时调整全部已合成音效与 BGM。"""
        CONFIG['volume'] = clamp(float(vol), 0.0, 1.0)
        if not self.ok:
            return
        for attr in ('select', 'confirm', 'cancel', 'jump', 'hit1', 'hit2',
                     'guard', 'whiff', 'skill', 'super', 'ko', 'win', 'fight', 'bgm'):
            snd = getattr(self, attr, None)
            if snd:
                try:
                    base = 0.5 if attr == 'bgm' else 1.0
                    snd.set_volume(base * CONFIG['volume'])
                except Exception:
                    pass

    def _make_all(self):
        self.select = self._mk(synth(520, 760, 0.09, 0.22, 'tri'))
        self.confirm = self._mk(synth(440, 880, 0.14, 0.26, 'tri'))
        self.cancel = self._mk(synth(360, 200, 0.1, 0.2, 'tri'))
        self.jump = self._mk(synth(240, 460, 0.08, 0.1, 'sine'))
        self.hit1 = self._mk(synth(240, 75, 0.08, 0.18, 'square'))
        self.hit2 = self._mk(synth(170, 50, 0.12, 0.26, 'square'))
        self.guard = self._mk(synth(320, 200, 0.07, 0.16, 'tri'))
        self.whiff = self._mk(synth(300, 240, 0.06, 0.06, 'sine'))
        self.skill = self._mk(synth(520, 110, 0.2, 0.22, 'saw'))
        self.super = self._mk(synth(140, 38, 0.55, 0.3, 'saw'))
        self.ko = self._mk(synth(95, 28, 0.6, 0.36, 'square'))
        self.win = self._mk(synth(392, 784, 0.52, 0.22, 'tri'))
        self.fight = self._mk(synth(330, 440, 0.38, 0.22, 'saw'))
        self.bgm = self._mk(synth_bgm(), 0.5)

    def play(self, name):
        if not self.ok or CONFIG.get('mute', False):
            return
        try:
            snd = getattr(self, name, None)
            if snd:
                snd.play()
        except Exception:
            pass

    def stop_bgm(self):
        if not self.ok or not self.bgm:
            return
        try:
            self.bgm.stop()
        except Exception:
            pass

    def start_bgm(self, section='fight'):
        if not self.ok or not self.bgm or CONFIG.get('mute', False):
            return
        want = CONFIG.get('bgm_fight' if section == 'fight' else 'bgm_menu', True)
        if not want:
            return
        try:
            self.bgm.play(loops=-1)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 角色数据（按顶层 BUILD_CONST_KEY_MAP 序列还原）
# ---------------------------------------------------------------------------
# 每招帧数口径：startup=前摇, active=生效帧, recovery=收招；on_block=被防后攻防差值(帧, 负为可被惩罚)
# 攻击表在原始 dur/recover 基础上派生帧段，便于平衡调试与后续帧数据面板。
def _frame_parts(dur, recover, active_ratio=(0.30, 0.62)):
    active = dur * (active_ratio[1] - active_ratio[0])
    startup = dur * active_ratio[0]
    recovery = max(0.0, recover + max(0.0, dur * (1 - active_ratio[1])))
    return {
        'startup': round(startup, 3),
        'active': round(active, 3),
        'recovery': round(recovery, 3),
        'on_block': -round((recovery + active * 0.4) * FRAME_RATE, 1),
        'on_hit': round((active * 0.4 - recover) * FRAME_RATE, 1),
    }


def _patch_attacks(defd):
    for a in defd['attacks']:
        a.update(_frame_parts(a['dur'], a['recover']))
        a['hitzone'] = 'mid'
    for k in ('skill', 'super'):
        d = defd[k]
        d.update(_frame_parts(d['dur'], 0.12, (0.25, 0.80)))
        d['hitzone'] = 'high'
    return defd


FIGHTERS = {
    'rex': {
        'name': '雷克斯', 'sub': '铁拳',
        'color': (255, 90, 77), 'color2': (255, 154, 77), 'skin': (240, 178, 122),
        'hp': 100, 'speed': 360, 'jump': -980,
        'attacks': [
            {'dmg': 6, 'kb': 120, 'stun': 0.30, 'range': 70, 'yoff': 24, 'dur': 0.36, 'recover': 0.12},
            {'dmg': 7, 'kb': 170, 'stun': 0.32, 'range': 76, 'yoff': 16, 'dur': 0.42, 'recover': 0.14},
            {'dmg': 12, 'kb': 300, 'stun': 0.46, 'range': 84, 'yoff': 34, 'dur': 0.54, 'recover': 0.18},
        ],
        'skill': {'dmg': 14, 'kb': 340, 'stun': 0.45, 'dur': 0.60, 'kind': 'wave', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 32, 'kb': 540, 'stun': 0.70, 'dur': 0.85, 'kind': 'slam', 'energy': 80},
    },
    'zero': {
        'name': '疾风', 'sub': '忍者',
        'color': (77, 210, 255), 'color2': (143, 247, 255), 'skin': (245, 201, 153),
        'hp': 100, 'speed': 415, 'jump': -1040,
        'attacks': [
            {'dmg': 5, 'kb': 110, 'stun': 0.28, 'range': 66, 'yoff': 22, 'dur': 0.30, 'recover': 0.10},
            {'dmg': 7, 'kb': 160, 'stun': 0.31, 'range': 72, 'yoff': 14, 'dur': 0.36, 'recover': 0.12},
            {'dmg': 10, 'kb': 280, 'stun': 0.42, 'range': 80, 'yoff': 28, 'dur': 0.48, 'recover': 0.16},
        ],
        'skill': {'dmg': 13, 'kb': 330, 'stun': 0.42, 'dur': 0.55, 'kind': 'dash', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 34, 'kb': 500, 'stun': 0.65, 'dur': 1.00, 'kind': 'multidash', 'energy': 80},
    },
    'iron': {
        'name': '铁山', 'sub': '巨熊',
        'color': (255, 200, 90), 'color2': (255, 160, 60), 'skin': (214, 150, 95),
        'hp': 100, 'speed': 320, 'jump': -930,
        'attacks': [
            {'dmg': 8, 'kb': 130, 'stun': 0.32, 'range': 78, 'yoff': 26, 'dur': 0.40, 'recover': 0.14},
            {'dmg': 9, 'kb': 180, 'stun': 0.34, 'range': 84, 'yoff': 18, 'dur': 0.46, 'recover': 0.16},
            {'dmg': 13, 'kb': 320, 'stun': 0.48, 'range': 92, 'yoff': 36, 'dur': 0.58, 'recover': 0.20},
        ],
        'skill': {'dmg': 0, 'kb': 0, 'stun': 0.0, 'dur': 0.55, 'kind': 'armor', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 36, 'kb': 560, 'stun': 0.75, 'dur': 0.90, 'kind': 'slam', 'energy': 80},
    },
    'yan': {
        'name': '炎姬', 'sub': '舞者',
        'color': (255, 120, 60), 'color2': (255, 200, 120), 'skin': (245, 201, 153),
        'hp': 100, 'speed': 380, 'jump': -990,
        'attacks': [
            {'dmg': 6, 'kb': 115, 'stun': 0.29, 'range': 70, 'yoff': 24, 'dur': 0.34, 'recover': 0.12},
            {'dmg': 7, 'kb': 165, 'stun': 0.31, 'range': 76, 'yoff': 16, 'dur': 0.40, 'recover': 0.14},
            {'dmg': 11, 'kb': 290, 'stun': 0.44, 'range': 84, 'yoff': 32, 'dur': 0.52, 'recover': 0.18},
        ],
        'skill': {'dmg': 14, 'kb': 330, 'stun': 0.44, 'dur': 0.60, 'kind': 'wave', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 33, 'kb': 520, 'stun': 0.70, 'dur': 0.95, 'kind': 'storm', 'energy': 80},
    },
    'yao': {
        'name': '夜枭', 'sub': '猎手',
        'color': (170, 90, 255), 'color2': (220, 160, 255), 'skin': (230, 214, 190),
        'hp': 100, 'speed': 400, 'jump': -1000,
        'attacks': [
            {'dmg': 5, 'kb': 105, 'stun': 0.27, 'range': 74, 'yoff': 22, 'dur': 0.30, 'recover': 0.10},
            {'dmg': 6, 'kb': 155, 'stun': 0.30, 'range': 80, 'yoff': 14, 'dur': 0.36, 'recover': 0.12},
            {'dmg': 9, 'kb': 270, 'stun': 0.42, 'range': 88, 'yoff': 28, 'dur': 0.48, 'recover': 0.16},
        ],
        'skill': {'dmg': 12, 'kb': 300, 'stun': 0.40, 'dur': 0.65, 'kind': 'fan', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 30, 'kb': 420, 'stun': 0.55, 'dur': 1.10, 'kind': 'barrage', 'energy': 80},
    },
    'kago': {
        'name': '卡戈', 'sub': '巨蟒',
        'color': (90, 200, 120), 'color2': (150, 240, 170), 'skin': (190, 150, 105),
        'hp': 100, 'speed': 350, 'jump': -950,
        'attacks': [
            {'dmg': 7, 'kb': 125, 'stun': 0.30, 'range': 66, 'yoff': 24, 'dur': 0.38, 'recover': 0.13},
            {'dmg': 8, 'kb': 175, 'stun': 0.33, 'range': 72, 'yoff': 16, 'dur': 0.44, 'recover': 0.15},
            {'dmg': 12, 'kb': 310, 'stun': 0.47, 'range': 80, 'yoff': 34, 'dur': 0.56, 'recover': 0.19},
        ],
        'skill': {'dmg': 15, 'kb': 420, 'stun': 0.52, 'dur': 0.58, 'kind': 'grab', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 36, 'kb': 120, 'stun': 0.30, 'dur': 1.15, 'kind': 'multidash', 'energy': 80},
    },
    'ling': {
        'name': '凌霜', 'sub': '剑客',
        'color': (200, 225, 255), 'color2': (140, 180, 255), 'skin': (245, 230, 215),
        'hp': 100, 'speed': 385, 'jump': -1000,
        'attacks': [
            {'dmg': 6, 'kb': 115, 'stun': 0.29, 'range': 72, 'yoff': 24, 'dur': 0.32, 'recover': 0.11},
            {'dmg': 7, 'kb': 165, 'stun': 0.31, 'range': 78, 'yoff': 16, 'dur': 0.38, 'recover': 0.13},
            {'dmg': 11, 'kb': 295, 'stun': 0.45, 'range': 86, 'yoff': 32, 'dur': 0.50, 'recover': 0.17},
        ],
        'skill': {'dmg': 15, 'kb': 180, 'stun': 0.22, 'dur': 0.95, 'kind': 'multidash', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 36, 'kb': 130, 'stun': 0.25, 'dur': 1.25, 'kind': 'multidash', 'energy': 80},
    },
    'thunder': {
        'name': '雷霆', 'sub': '电光',
        'color': (255, 220, 60), 'color2': (255, 240, 150), 'skin': (245, 201, 153),
        'hp': 100, 'speed': 440, 'jump': -1060,
        'attacks': [
            {'dmg': 5, 'kb': 105, 'stun': 0.26, 'range': 68, 'yoff': 22, 'dur': 0.28, 'recover': 0.09},
            {'dmg': 6, 'kb': 155, 'stun': 0.29, 'range': 74, 'yoff': 14, 'dur': 0.34, 'recover': 0.11},
            {'dmg': 10, 'kb': 270, 'stun': 0.40, 'range': 82, 'yoff': 28, 'dur': 0.46, 'recover': 0.15},
        ],
        'skill': {'dmg': 13, 'kb': 260, 'stun': 0.40, 'dur': 0.50, 'kind': 'blink', 'energy': SKILL_ENERGY_COST},
        'super': {'dmg': 32, 'kb': 360, 'stun': 0.50, 'dur': 1.05, 'kind': 'thunder', 'energy': 80},
    },
}

ORDER = ['rex', 'zero', 'iron', 'yan', 'yao', 'kago', 'ling', 'thunder']

# D1 帧精灵表骨架：动作 -> 帧序号序列（占位 3 帧循环；外部精灵表接入后按帧切图，
# 当前仍以参数化人形兜底绘制，方向由 f.dir 翻转）。表结构预留：ACTION_FRAMES[pose] = [f0, f1, f2]
ACTION_FRAMES = {
    'idle': [0, 1, 2],
    'walk': [0, 1, 2, 1],
    'jump': [0, 1],
    'attack': [0, 1, 2],
    'skill': [0, 1, 2],
    'super': [0, 1, 2, 3],
    'guard': [0],
    'hit': [0, 1],
    'ko': [0, 1, 2],
    'down': [0],
}


def pose_frame(f, pose):
    """返回当前姿态在帧表中的占位帧序号；帧表缺失时回 0（人形兜底）。"""
    seq = ACTION_FRAMES.get(pose, [0])
    if not seq:
        return 0
    idx = int(f.anim * 10) % len(seq)
    return seq[clamp(idx, 0, len(seq) - 1)]


for _def in FIGHTERS.values():
    _patch_attacks(_def)
del _def

SKILL_NAMES = {
    'rex': '爆裂冲击波', 'zero': '瞬影斩', 'iron': '铁壁', 'yan': '烈焰波',
    'yao': '手里剑连射', 'kago': '锁喉摔', 'ling': '三段斩', 'thunder': '电光一闪',
}
SUPER_NAMES = {
    'rex': '流星重锤', 'zero': '八刀·风卷', 'iron': '泰山压顶', 'yan': '凤凰炎舞',
    'yao': '万箭齐发', 'kago': '地狱绞杀', 'ling': '月华·十二连斩', 'thunder': '雷神降临',
}
SKILL_DESC = {
    'rex': '向前发射一道冲击波', 'zero': '向前突进斩击', 'iron': '防御强化·受到的伤害减半',
    'yan': '向前发射一道火焰波', 'yao': '一次性甩出三枚手里剑', 'kago': '贴身突进锁喉摔',
    'ling': '三段突进连斩', 'thunder': '瞬移到对手身侧出拳',
}
SUPER_DESC = {
    'rex': '跃起后重锤砸地', 'zero': '五段突进连斩·刀刃风卷', 'iron': '跃起后泰山压顶砸地',
    'yan': '以自身为中心的大范围火焰风暴', 'yao': '天空落下十枚暗器弹幕', 'kago': '五段连续突进绞杀',
    'ling': '五段剑气突进·月华连斩', 'thunder': '全屏多段落雷轰击',
}

SELECT_TIP_W, SELECT_TIP_H = 348, 186


def dmg_note(kind, dmg, is_super=False):
    """技能/大招的伤害说明文本（按 dmg_note 反汇编还原）。"""
    if kind == 'multidash':
        n = 5 if is_super else 3
        return '%d×%d段' % (math.ceil(dmg / n), n)
    if kind == 'fan':
        return '%d×3枚' % max(3, dmg // 3)
    if kind == 'storm':
        return '%d×2段' % math.ceil(dmg / 2)
    if kind == 'thunder':
        return '%d×3段' % math.ceil(dmg / 3)
    if kind == 'barrage':
        return '%d×10枚' % max(2, dmg // 6)
    if kind == 'armor':
        return '减伤50%·持续4秒'
    return '伤害%d' % dmg


# ---------------------------------------------------------------------------
# AI 难度表（按顶层常量序列还原：简单 / 普通 / 困难）
# ---------------------------------------------------------------------------
AI_LEVELS = [
    {
        'name': '简单', 're': (0.45, 0.75), 'super': 0.10, 'skill': 0.18,
        'atk': 0.42, 'guard': 0.55, 'jump': 0.72, 'close': 190, 'gap': 100,
    },
    {
        'name': '普通', 're': (0.22, 0.42), 'super': 0.40, 'skill': 0.40,
        'atk': 0.52, 'guard': 0.84, 'jump': 0.88, 'close': 180, 'gap': 70,
    },
    {
        'name': '困难', 're': (0.14, 0.28), 'super': 0.45, 'skill': 0.62,
        'atk': 0.72, 'guard': 0.90, 'jump': 0.94, 'close': 170, 'gap': 50,
    },
]

# ---------------------------------------------------------------------------
# 渲染造型表（从顶层 BUILD 序列求值还原）
# ---------------------------------------------------------------------------
# 通用人形参数：躯干宽 w、腿/手臂/肤色、发型 hair、装饰 deco、点缀色 accent
GEN = {
    'iron': {'w': 34, 'leg': (52, 46, 28), 'arm': (74, 62, 40), 'skin': (214, 150, 95),
             'hair': 'helm', 'deco': 'fist', 'accent': (255, 220, 130)},
    'yan': {'w': 20, 'leg': (58, 34, 34), 'arm': (72, 42, 38), 'skin': (245, 201, 153),
            'hair': 'long_fire', 'deco': 'tail', 'accent': (255, 200, 120)},
    'yao': {'w': 20, 'leg': (40, 36, 64), 'arm': (50, 44, 80), 'skin': (230, 214, 190),
            'hair': 'hood', 'deco': 'scarf', 'accent': (220, 160, 255)},
    'kago': {'w': 28, 'leg': (36, 56, 44), 'arm': (46, 70, 54), 'skin': (190, 150, 105),
             'hair': 'bald', 'deco': 'bands', 'accent': (150, 240, 170)},
    'ling': {'w': 18, 'leg': (68, 72, 92), 'arm': (82, 86, 106), 'skin': (245, 230, 215),
             'hair': 'long', 'deco': 'blade', 'accent': (140, 180, 255)},
    'thunder': {'w': 16, 'leg': (60, 58, 32), 'arm': (76, 72, 40), 'skin': (245, 201, 153),
                'hair': 'spike', 'deco': 'bolt', 'accent': (255, 240, 150)},
}

FIG_SCALE = 1.25

DIFF_DESC = [
    'AI 反应较慢，很少防守，技能使用少',
    '攻守均衡，会使用技能与必杀',
    '反应快、防守积极，频繁连招与必杀',
]
DIFF_COLOR = [(140, 210, 140), (255, 214, 90), (255, 120, 90)]

_FONTS = {}
_FONT_PATHS = (
    'C:\\Windows\\Fonts\\msyh.ttc',
    'C:\\Windows\\Fonts\\msyhbd.ttc',
    'C:\\Windows\\Fonts\\simhei.ttf',
)


# ---------------------------------------------------------------------------
# 联机：行缓冲收发 + 主机/客户端（按 recv_line / send_json / NetHost / NetClient 还原）
# ---------------------------------------------------------------------------
def recv_line(sock, buf):
    """从非阻塞套接字读取，返回 (消息列表, 剩余缓冲)；断开返回 None。"""
    try:
        data = sock.recv(NET_RECV_BUF)
        if not data:
            return None
        buf += data
    except BlockingIOError:
        pass
    except OSError:
        return None
    if len(buf) > NET_MAX_BUF:
        # 对端持续发送但不换行，缓冲膨胀超限，断开连接
        return None

    msgs = []
    while b'\n' in buf:
        line, buf = buf.split(b'\n', 1)
        line = line.strip()
        if not line:
            continue
        try:
            msgs.append(json.loads(line.decode('utf-8')))
        except Exception:
            pass
    return msgs, buf


def send_json(sock, obj):
    try:
        sock.sendall((json.dumps(obj, ensure_ascii=False) + '\n').encode('utf-8'))
        return True
    except Exception:
        return False


def _safe_ts(raw, now):
    """远端心跳时间戳收敛：非数值回退当前时刻，避免 RTT 计算抛 TypeError。"""
    try:
        return float(raw)
    except (TypeError, ValueError):
        return now


class NetHost:
    """房主：绑定 PORT_BASE 起前 NET_PORT_SCAN 个端口，等待客人连接。"""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.setblocking(False)
        self.port = PORT_BASE
        bound = False
        for i in range(NET_PORT_SCAN):
            try:
                self.sock.bind(('0.0.0.0', PORT_BASE + i))
                self.port = PORT_BASE + i
                bound = True
                break
            except OSError:
                continue
        if not bound:
            raise OSError('无法绑定端口')
        self.sock.listen(1)
        self.client = None
        self.connected = False
        self.cli_buf = b''
        self.last_recv = time.time()
        self.last_hb = time.time()
        self.rtt = 0.0

    def poll(self):
        if not self.connected:
            try:
                c, _ = self.sock.accept()
                c.setblocking(False)
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.client = c
                self.connected = True
                self.last_recv = time.time()
                send_json(c, {'t': 'hello', 'you': 1, 'port': self.port})
                return []
            except (BlockingIOError, OSError):
                return []
        res = recv_line(self.client, self.cli_buf)
        if res is None:
            self.close()
            return None
        msgs, self.cli_buf = res
        now = time.time()
        if msgs:
            self.last_recv = now
            for m in msgs:
                if m.get('t') == 'ping':
                    self.last_pong = now
                    self.rtt = max(0.0, now - _safe_ts(m.get('ts', now), now))
                elif m.get('t') == 'pong':
                    self.rtt = max(0.0, now - _safe_ts(m.get('ts', now), now))
        elif now - self.last_recv > NET_TIMEOUT:
            self.close()
            return None
        # C4 心跳保活：空闲间隔到点即发 ping，维持 NAT 映射并探测往返
        if now - self.last_hb >= CONFIG.get('net_heartbeat', 1.0):
            self.last_hb = now
            send_json(self.client, {'t': 'ping', 'ts': now})
        return msgs

    def send(self, msg):
        if self.connected:
            send_json(self.client, msg)

    def send_state(self, g):
        if self.connected:
            send_json(self.client, g.to_state_dict())

    def close(self):
        self.connected = False
        try:
            if self.client:
                self.client.close()
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class NetClient:
    """客人：连接指定 IP 与端口。"""

    def __init__(self, ip, port=PORT_BASE):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(NET_CONNECT_TIMEOUT)
        self.sock.connect((ip, port))
        self.sock.setblocking(False)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.buf = b''
        self.connected = True
        self.last_recv = time.time()
        self.last_hb = time.time()
        self.rtt = 0.0
        send_json(self.sock, {'t': 'join'})

    def poll(self):
        res = recv_line(self.sock, self.buf)
        if res is None:
            self.close()
            return None
        msgs, self.buf = res
        now = time.time()
        if msgs:
            self.last_recv = now
            kept = []
            for m in msgs:
                if m.get('t') == 'ping':
                    # 应答心跳回 pong，携带时间戳供对端算 RTT
                    send_json(self.sock, {'t': 'pong', 'ts': _safe_ts(m.get('ts', now), now)})
                elif m.get('t') == 'pong':
                    self.rtt = max(0.0, now - _safe_ts(m.get('ts', now), now))
                else:
                    kept.append(m)
            msgs = kept
        elif now - self.last_recv > NET_TIMEOUT:
            self.close()
            return None
        if now - self.last_hb >= CONFIG.get('net_heartbeat', 1.0):
            self.last_hb = now
            send_json(self.sock, {'t': 'ping', 'ts': now})
        return msgs

    def send(self, msg):
        if self.connected:
            return send_json(self.sock, msg)
        return False

    def close(self):
        self.connected = False
        try:
            self.sock.close()
        except Exception:
            pass


def client_input_mask(inp):
    """把输入字典压成位掩码（左/右/跳/防/攻/技/大/下）。"""
    m = 0
    if inp.get('left'):
        m |= 1
    if inp.get('right'):
        m |= 2
    if inp.get('jump'):
        m |= 4
    if inp.get('guard'):
        m |= 8
    if inp.get('atk'):
        m |= 16
    if inp.get('skill'):
        m |= 32
    if inp.get('super'):
        m |= 64
    if inp.get('down'):
        m |= 128
    return m


def dummy_fighter(sd):
    """从状态字典还原一个临时 Fighter 用于演示/校验；远端数值做边界收敛。"""
    if not isinstance(sd, dict):
        sd = {}
    def_id = safe_pick_key(sd.get('def_id'), 'rex')
    f = Fighter(0, def_id)
    f.x = safe_state_num(sd.get('x'), 0, W)
    f.y = safe_state_num(sd.get('y'), 0, H)
    f.dir = 1 if sd.get('dir', 1) >= 0 else -1
    f.hp = safe_state_num(sd.get('hp'), 0, f.defd['hp'])
    f.trail_hp = safe_state_num(sd.get('trail'), 0, f.defd['hp'])
    f.energy = safe_state_num(sd.get('energy'), 0, ENERGY_MAX)
    f.state = sd['state'] if isinstance(sd.get('state'), str) else 'idle'
    f.chain = safe_state_num(sd.get('chain'), 0, 8, 0)
    f.hitstun = safe_state_num(sd.get('hitstun'), 0, 10.0)
    f.on_ground = bool(sd.get('on_g', True))
    f.ko_t = safe_state_num(sd.get('ko_t'), 0, 10.0)
    f.win_t = safe_state_num(sd.get('win_t'), 0, 10.0)
    f.flash = safe_state_num(sd.get('flash'), 0, 1.0)
    f.anim = safe_state_num(sd.get('anim'), 0, 10.0)
    f.pose = sd['pose'] if isinstance(sd.get('pose'), str) else 'idle'
    f.def_buff_t = safe_state_num(sd.get('def_buff'), 0, 10.0)
    f.def_id = def_id
    f.guard_gauge = safe_state_num(sd.get('gauge'), 0, CONFIG['guard_gauge_max'])
    f.combo = int(safe_state_num(sd.get('combo'), 0, 99, 0))
    f.combo_t = safe_state_num(sd.get('combo_t'), 0, CONFIG['combo_window'])
    f.juggle = int(safe_state_num(sd.get('juggle'), 0, CONFIG['juggle_max'], 0))
    f.break_t = safe_state_num(sd.get('break_t'), 0, CONFIG['guard_break_stun'])
    f.crouch = bool(sd.get('crouch', False))
    f.hit_dmg = safe_state_num(sd.get('hit_dmg'), 0, 9999.0)
    f.perfect_flash = bool(sd.get('perfect', False))
    f.down_t = safe_state_num(sd.get('down_t'), 0, CONFIG['down_stun'])
    f.tech_t = safe_state_num(sd.get('tech_t'), 0, CONFIG['tech_roll_window'])
    f.tech_used = bool(sd.get('tech_used', False))
    f.combo_hit = int(safe_state_num(sd.get('combo_hit'), 0, 99, 0))
    if sd.get('act_k'):
        f.act = {
            'kind': sd['act_k'],
            'def': {'dur': safe_state_num(sd.get('act_dur'), 0, 10.0)},
            't': safe_state_num(sd.get('act_t'), 0, 10.0),
            'dur': safe_state_num(sd.get('act_dur'), 0, 10.0),
            'mhits': [], 'slam_done': False,
        }
    else:
        f.act = None
    return f


# ---------------------------------------------------------------------------
# Fighter：战斗角色实体（__init__ / reset_round 按反汇编还原；行为方法桩）
# ---------------------------------------------------------------------------
class Fighter:
    def __init__(self, fid, def_id):
        self.id = fid
        self.def_id = def_id
        self.defd = FIGHTERS[def_id]
        self.x = SPAWN_X[fid]
        self.y = GROUND
        self.vx = 0.0
        self.vy = 0.0
        self.dir = 1 if fid == 0 else -1
        self.hp = float(self.defd['hp'])
        self.trail_hp = float(self.defd['hp'])
        self.energy = 0.0
        self.state = 'idle'
        self.act = None
        self.chain = 0
        self.buffered = False
        self.hitstun = 0.0
        self.on_ground = True
        self.facing_lock = False
        self.ko_t = 0.0
        self.win_t = 0.0
        self.flash = 0.0
        self.anim = 0.0
        self.pose = 'idle'
        self.def_buff_t = 0.0
        self.ai = False
        self.ai_t = 0.0
        self.ai_plan = 'approach'
        self.ai_act_done = True
        self.ai_guard_t = 0.0
        self.ai_diff = 1
        self.net_mask = 0
        self.net_prev = 0
        self.net_delay_buf = []   # C1 远端输入延迟环形缓冲（list of mask）
        self.net_last_ping = 0.0  # C4 最近心跳/往返计时
        # 机制扩展字段
        self.guard_gauge = CONFIG['guard_gauge_max']
        self.combo = 0            # 当前连段命中数（对受击方累计）
        self.combo_t = 0.0        # 连段计时，超时清零
        self.juggle = 0           # 本次浮空已被空中追打的段数
        self.buf_atk = 0          # 普攻预输入剩余帧数
        self.buf_skill = 0
        self.buf_super = 0
        self.buf_jump = 0
        self.break_t = 0.0        # 破防硬直剩余
        self.crouch = False
        self.tech_t = 0.0         # 受身输入窗口剩余（秒）
        self.down_t = 0.0         # 倒地硬直剩余（A8）
        self.tech_used = False    # 本次倒地/浮空是否已受身（每段硬直限一次）
        self.throw_tech = False   # 当帧被投方是否已输入拆投指令（一次性，命中后消费）
        self.throw_tech_hold = False  # 拆投指令保持标记（输入边沿写入，命中判定时读取）
        self.throw_tech_t = 0.0   # 拆投指令保持剩余时间（秒），近身窗口内衰减
        self.combo_hit = 0        # 攻击者视角本段连段命中数（与受击方 combo 同步）
        self.hit_dmg = 0.0        # 本连段累计伤害（HUD 展示用）
        self.guard_t = 0.0        # 当前持续防守时长（秒）
        self.guard_pressed = False  # 防守是否处于刚按下的边沿帧窗口内
        self.perfect = False      # 本次格挡是否完美格挡（当帧）
        self.perfect_flash = False  # 完美格挡残留标记（供 HUD/回归读取）
        # A9 复合指令：方向轨迹环形缓冲（指令式必杀/技能用，一键简化保留）
        self.dir_buf = []         # 最近方向符号序列：'L'/'R'/'D'/''
        self.dir_buf_t = 0.0      # 轨迹有效时长（秒）

    def reset_round(self):
        self.x = SPAWN_X[self.id]
        self.y = GROUND
        self.vx = 0.0
        self.vy = 0.0
        self.hp = float(self.defd['hp'])
        self.trail_hp = float(self.defd['hp'])
        self.energy = 0.0
        self.state = 'idle'
        self.act = None
        self.chain = 0
        self.buffered = False
        self.hitstun = 0.0
        self.on_ground = True
        self.facing_lock = False
        self.ko_t = 0.0
        self.win_t = 0.0
        self.flash = 0.0
        self.guard_gauge = CONFIG['guard_gauge_max']
        self.combo = 0
        self.combo_t = 0.0
        self.juggle = 0
        self.buf_atk = self.buf_skill = self.buf_super = self.buf_jump = 0
        self.break_t = 0.0
        self.crouch = False
        self.tech_used = False
        self.tech_t = 0.0
        self.throw_tech = False
        self.throw_tech_hold = False
        self.throw_tech_t = 0.0
        self.combo_hit = 0
        self.down_t = 0.0
        self.hit_dmg = 0.0
        self.guard_t = 0.0
        self.guard_pressed = False
        self.perfect = False
        self.perfect_flash = False
        self.dir_buf = []
        self.dir_buf_t = 0.0
        # 渲染/AI/远端输入残留字段一并复位，避免跨回合继承旧状态
        self.anim = 0.0
        self.pose = 'idle'
        self.def_buff_t = 0.0
        self.ai_t = 0.0
        self.ai_plan = 'approach'
        self.ai_act_done = True
        self.ai_guard_t = 0.0
        self.net_mask = 0
        self.net_prev = 0
        self.net_delay_buf = []
        self.net_last_ping = 0.0

    # --- 动作 / 战斗行为（已按 update_act / hit_test / deal_hit 反汇编还原） ---
    def make_act(self, idx):
        a = self.defd['attacks'][idx]
        reach = 130 if a['dur'] >= 0.5 else 70
        return {
            'kind': 'a%d' % (idx + 1), 'def': a,
            't': 0.0, 'dur': a['dur'],
            'active0': a['dur'] * 0.3, 'active1': a['dur'] * 0.62,
            'hit_done': False, 'dash_v': 0.0, 'mhits': [], 'slam_done': False,
            'reach': reach,
        }

    def _in_cancel_window(self):
        """普攻进入后摇取消窗口：剩余时间小于 cancel_window。"""
        a = self.act
        return a and a['kind'] in ('a1', 'a2', 'a3') and \
            (a['dur'] - a['t']) <= CONFIG['cancel_window']

    def start_attack(self, idx=0):
        if self.state == 'attack':
            if self.chain < 2 and self._in_cancel_window():
                self.buffered = True
            return False
        if self.on_ground and self.state == 'guard':
            return False
        self.state = 'attack'
        self.act = self.make_act(idx)
        self.chain = idx
        self.buffered = False
        self.buf_atk = 0
        self.facing_lock = True
        return True

    def start_attack2(self, idx=1):
        self.state = 'attack'
        self.act = self.make_act(idx)
        self.chain = idx
        self.buffered = False
        self.facing_lock = True

    def start_skill(self, g):
        # 取消窗口内允许普攻接技能；否则站立状态才接受
        if self.on_ground and self.state == 'guard':
            return False
        if self.state in ('attack',) and not self._in_cancel_window():
            return False
        if not motion_has_qcf(self):
            return False
        d = self.defd['skill']
        if self.energy < d['energy']:
            return False
        self.state = 'skill'
        self.facing_lock = True
        self.energy = max(0.0, self.energy - d['energy'])
        self.act = {
            'kind': 'skill', 'def': d,
            't': 0.0, 'dur': d['dur'],
            'active0': d['dur'] * 0.25, 'active1': d['dur'] * 0.85,
            'hit_done': False, 'dash_v': 0.0, 'mhits': [], 'slam_done': False,
        }
        kind = d['kind']
        if kind == 'wave':
            color = (255, 150, 80) if self.def_id == 'yan' else (255, 240, 180)
            g.projs.append({
                'x': self.x + self.dir * 46, 'y': self.y - 58,
                'vx': self.dir * 580.0,
                'dmg': d['dmg'], 'kb': d['kb'], 'stun': d['stun'],
                'from': self.id, 'life': 1.5, 't': 0.0, 'color': color,
            })
        elif kind == 'fan':
            for i, yo in enumerate((-62, -48, -34)):
                g.projs.append({
                    'x': self.x + self.dir * 46, 'y': self.y + yo,
                    'vx': self.dir * 620.0,
                    'dmg': max(3, d['dmg'] // 3), 'kb': d['kb'] * 0.7,
                    'stun': d['stun'] * 0.8,
                    'from': self.id, 'life': 1.2 - i * 0.12, 't': 0.0,
                    'color': (190, 120, 255),
                })
        elif kind == 'dash':
            self.act['dash_v'] = 660.0
            add_ghost(g, self, 7)
        elif kind == 'multidash':
            self.act['dash_v'] = 620.0
            add_ghost(g, self, 10)
        elif kind == 'grab':
            self.act['dash_v'] = 560.0
            self.act['active0'] = 0.3
            self.act['active1'] = 0.62
        elif kind == 'blink':
            other = g.fighters[1 - self.id]
            self.x = clamp(other.x - self.dir * 60, 78, W - 78)
            self.act['dash_v'] = 780.0
            add_ghost(g, self, 9)
        elif kind == 'armor':
            self.def_buff_t = 4.0
            self.act['hit_done'] = True
            g.floats.append({
                'x': self.x, 'y': self.y - 130, 's': '铁壁',
                'c': GOLD, 'z': 22, 't': 0.0, 'life': 0.9,
            })
            g.shake = max(g.shake, 6.0)
            spawn_sparks(g, self.x, self.y - 60, GOLD, 16)
        g.sfx.play('skill')
        return True

    def start_super(self, g):
        if self.on_ground and self.state == 'guard':
            return False
        if self.state in ('attack',) and not self._in_cancel_window():
            return False
        if not motion_has_qcf(self):
            return False
        if self.energy < ENERGY_MAX:
            return False
        d = self.defd['super']
        self.state = 'super'
        self.facing_lock = True
        self.energy = 0.0
        self.act = {
            'kind': 'super', 'def': d,
            't': 0.0, 'dur': d['dur'],
            'active0': d['dur'] * 0.3, 'active1': d['dur'] * 0.8,
            'hit_done': False, 'dash_v': 0.0, 'mhits': [], 'slam_done': False,
        }
        g.sfx.play('super')
        g.shake = max(g.shake, 12.0)
        kind = d['kind']
        if kind == 'multidash':
            self.act['dash_v'] = 880.0
            add_ghost(g, self, 14)
        elif kind == 'storm':
            self.act['dash_v'] = 0.0
            g.shake = max(g.shake, 18.0)
        elif kind == 'barrage':
            other = g.fighters[1 - self.id]
            base = clamp(other.x, 120, W - 120)
            for i in range(10):
                px = clamp(base + (i - 4.5) * 26 + rnd(-8, 8), 80, W - 80)
                py = -30 - i * 8
                g.projs.append({
                    'x': px, 'y': py, 'vx': 0.0, 'vy': 640.0 + rnd(0, 80),
                    'dmg': max(2, d['dmg'] // 6), 'kb': d['kb'] * 0.6, 'stun': 0.22,
                    'from': self.id, 'life': 2.2, 't': 0.0, 'color': (170, 90, 255),
                })
            g.shake = max(g.shake, 14.0)
        elif kind == 'thunder':
            self.act['dash_v'] = 0.0
            g.shake = max(g.shake, 22.0)
        return True

    def apply_physics(self, other, dt):
        self.vy += GRAV * dt
        if self.vy > CONFIG['max_fall']:
            self.vy = CONFIG['max_fall']
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.y >= GROUND:
            self.y = GROUND
            self.vy = 0.0
            self.on_ground = True
        clamp_wall(self)
        # 近身推挤（按反汇编：self 在右则 self 右推、other 左推）
        dx = self.x - other.x
        push_range = CONFIG['body_push_range']
        if abs(dx) < push_range and abs(self.y - other.y) < CONFIG['body_push_y']:
            push = (push_range - abs(dx)) * 0.5 + 0.5
            if self.x > other.x:
                self.x += push
                other.x -= push
            else:
                self.x -= push
                other.x += push
        clamp_wall(self)
        clamp_wall(other)
        # 地面角色不叠加重力：站稳后 y 固定地面、vy 回零，避免被重力吸向空中
        if self.on_ground and self.state in ('idle', 'walk', 'guard', 'jump'):
            self.y = GROUND
            self.vy = 0.0
        # 兜底：y 越过地面一律钳回地面（负 vy 向上、正 vy 向下）
        if self.y >= GROUND:
            self.y = GROUND
            self.vy = 0.0
            self.on_ground = True

    def update_act(self, other, g, dt):
        a = self.act
        if not a:
            return
        a['t'] += dt
        d = a['def']
        kind = d.get('kind')

        # slam 大招跃起/砸地轨迹
        if a['kind'] == 'super' and kind == 'slam':
            if a['t'] < 0.3:
                self.y = GROUND - 150 * (a['t'] / 0.3)
            elif a['t'] < 0.55:
                self.y = GROUND - 150 + 150 * ease((a['t'] - 0.3) / 0.25)
            else:
                self.y = GROUND

        # 突进位移
        if a['dash_v']:
            self.x += a['dash_v'] * dt * self.dir
            clamp_wall(self)
            a['dash_v'] *= CONFIG['dash_decay']

        # 多段突进类（skill multidash / super multidash）
        if kind == 'multidash':
            hs = (0.2, 0.38, 0.56) if a['kind'] == 'skill' else (0.3, 0.44, 0.58, 0.72, 0.86)
            for h in hs:
                if h in a['mhits']:
                    continue
                if a['t'] >= h:
                    a['mhits'].append(h)
                    hit_test(self, other, {
                        'dmg': math.ceil(d['dmg'] / len(hs)),
                        'kb': 90, 'stun': 0.16,
                    }, a['kind'], 30, g)
        elif a['kind'] == 'super' and kind == 'storm':
            for h in (0.38, 0.58):
                if h in a['mhits']:
                    continue
                if a['t'] >= h:
                    a['mhits'].append(h)
                    hit_test(self, other, {
                        'dmg': math.ceil(d['dmg'] / 2),
                        'kb': d['kb'] * 0.8, 'stun': 0.42,
                    }, 'super', 260, g, full=True)
                    spawn_sparks(g, other.x, other.y - 40, (255, 150, 60), 14)
        elif a['kind'] == 'super' and kind == 'thunder':
            for h in (0.45, 0.62, 0.79):
                if h in a['mhits']:
                    continue
                if a['t'] >= h:
                    a['mhits'].append(h)
                    hit_test(self, other, {
                        'dmg': math.ceil(d['dmg'] / 3),
                        'kb': d['kb'] * 0.7, 'stun': 0.36,
                    }, 'super', W * 2, g, full=True)
                    g.shake = max(g.shake, 16.0)
        else:
            # 普通普攻 / 单次技能：在主动帧窗口内判定一次
            if not a['hit_done'] and a['active0'] <= a['t'] <= a['active1']:
                k = 'skill' if a['kind'] == 'skill' else 'attack'
                hit_test(self, other, d, k, d.get('range', 100), g)

        # 主动帧结束后标记挥空
        if not a['hit_done'] and a['t'] > a['active1']:
            a['hit_done'] = True
            if a['kind'] in ('a1', 'a2', 'a3'):
                g.sfx.play('whiff')

        # 动作结束：连段或回到 idle
        if a['t'] >= d['dur']:
            if a['kind'] in ('a1', 'a2', 'a3') and self.chain < 2 and self.buffered:
                self.start_attack2(self.chain + 1)
                return
            self.state = 'idle'
            self.act = None
            self.chain = 0
            self.buffered = False
            self.facing_lock = False
            self.vx = 0.0

    def hit_test(self, other, d, kind, range_, g, full=False):
        a = self.act
        if kind != 'super' and a and a['hit_done']:
            return

        # slam 大招：落地砸地，近身全屏判定
        if a and a['kind'] == 'super' and self.defd['super']['kind'] == 'slam':
            if a['t'] >= 0.55 and not a['slam_done']:
                if abs(other.x - self.x) < 165 and abs(other.y - self.y) < 110:
                    a['slam_done'] = True
                    deal_hit(self, other, d, 'super', g)
                    g.shake = max(g.shake, 16.0)
                    spawn_sparks(g, self.x, GROUND - 8, GOLD, 20)
                    g.events.append({'t': 'spark', 'x': self.x, 'y': GROUND - 8,
                                     'c': GOLD, 'n': 20})
            return

        # 投技：近身短盒，无视格挡；必须地面近身
        if a and a['def'].get('kind') == 'grab':
            if abs(other.x - self.x) < CONFIG['throw_range'] and \
                    abs(other.y - self.y) < 60:
                # A7 拆投：被投方在拆投窗口内同步输入投/普攻指令，判定相碰拆投，双方弹开无伤害
                if (other.throw_tech_hold or other.throw_tech) and other.on_ground:
                    a['hit_done'] = True
                    other.throw_tech_hold = False
                    other.throw_tech = False
                    self.vx = -self.dir * 200
                    other.vx = self.dir * 200
                    g.events.append({'t': 'text', 'x': other.x, 'y': other.y - 130,
                                     's': '拆投!', 'c': (170, 220, 255), 'z': 22})
                    g.sfx.play('guard')
                    spawn_ring(g, other.x, other.y - 60, (170, 220, 255), big=False)
                    return
                a['hit_done'] = True
                deal_hit(self, other, d, 'skill', g)
            return

        if full:
            bx = self.x
            bw = range_
        else:
            bx = self.x + self.dir * (range_ / 2 + 10)
            bw = range_

        if abs(other.x - bx) < bw / 2 + 16 and \
                abs(other.y - (self.y - d.get('yoff', 28))) < 42:
            if a:
                a['hit_done'] = True
            deal_hit(self, other, d, kind, g)

    def _is_throw(self):
        return self.act and self.act['def'].get('kind') == 'grab'

    def deal_hit(self, other, d, kind, g):
        f = self
        is_break = kind in ('skill', 'super')
        is_throw = self._is_throw()
        # 投技无视格挡；其余按防御状态与上下段判定
        blocked = (not is_throw) and other.state == 'guard' and not is_break
        zone = d.get('hitzone', 'mid')

        if blocked:
            # 上下段克制：蹲防可挡上段，站防可挡中段；被克则破防成功
            if zone == 'high' and other.crouch:
                blocked = False
            elif zone == 'low' and not other.crouch:
                blocked = False

        # 完美格挡：进入防守后的短窗口内被打，免耗防御值、额外减伤并给攻击者硬直
        perfect = blocked and other.guard_pressed

        if blocked:
            if perfect:
                dmg = max(1, int(round(d['dmg'] * CONFIG['perfect_guard_dmg'])))
            else:
                dmg = max(1, int(round(d['dmg'] * CONFIG['block_dmg_scale'])))
        elif is_throw:
            dmg = CONFIG['throw_dmg']
        else:
            dmg = d['dmg']

        if other.def_buff_t > 0 and dmg > 0:
            dmg = max(1, int(round(dmg * CONFIG['def_buff_dmg_scale'])))

        other.hp = max(0.0, other.hp - dmg)
        other.flash = 1.0

        if blocked:
            other.perfect = perfect
            other.perfect_flash = perfect
            if perfect:
                # 完美格挡：不消耗防御值，攻击者被小幅弹开并附加硬直
                g.sfx.play('guard')
                g.events.append({'t': 'text', 'x': other.x, 'y': other.y - 138,
                                 's': '完美格挡!', 'c': GOLD, 'z': 22})
                g.shake = max(g.shake, 6.0)
                f.vx = -f.dir * CONFIG['perfect_guard_push']
                if f.state in ('attack', 'skill', 'super'):
                    f.state = 'hit'
                    f.hitstun = CONFIG['perfect_guard_stun']
                    f.act = None
                other.energy = min(ENERGY_MAX, other.energy + CONFIG['perfect_guard_energy'])
                return

            # 普通格挡：防御值消耗，耗尽进入破防
            other.guard_gauge -= CONFIG['guard_hit_cost']
            g.sfx.play('guard')
            g.events.append({'t': 'text', 'x': other.x, 'y': other.y - 118,
                             's': '防', 'c': (159, 178, 216), 'z': 15})
            other.vx = f.dir * d['kb'] * CONFIG['block_def_push_scale']
            f.vx = -f.dir * CONFIG['block_atk_push']
            f.energy = min(ENERGY_MAX, f.energy + ENERGY_BLOCK)
            if other.guard_gauge <= 0:
                other.guard_gauge = 0.0
                other.state = 'break'
                other.break_t = CONFIG['guard_break_stun']
                other.vx = f.dir * d['kb'] * CONFIG['break_def_push_scale']
                g.events.append({'t': 'text', 'x': other.x, 'y': other.y - 138,
                                 's': '破防!', 'c': GOLD, 'z': 28})
                g.shake = max(g.shake, 10.0)
            return

        # 浮空追打上限：空中目标已被追打 juggle_max 段后，后续浮空技不再抬升
        juggle_blocked = (not other.on_ground) and other.juggle >= CONFIG['juggle_max']

        other.state = 'hit'
        other.hitstun = d['stun'] if not is_throw else CONFIG['throw_stun']
        other.vx = f.dir * d['kb']
        other.juggle = other.juggle if other.on_ground else other.juggle + 1

        # 连击累计（记在受击方身上，HUD 展示攻击者连段视角）
        other.combo += 1
        other.combo_t = CONFIG['combo_window']
        other.hit_dmg += dmg
        f.combo_hit = other.combo
        # 受击后重置受身可用次数，开启受身输入窗口
        other.tech_used = False
        other.tech_t = CONFIG.get('tech_roll_window', 0.30)

        if kind == 'super' or is_throw:
            other.vy = CONFIG['juggle_up'] if not juggle_blocked else CONFIG['juggle_up_blocked']
            f.energy = min(ENERGY_MAX, f.energy + ENERGY_HIT * CONFIG['energy_super_hit'])
        else:
            if not juggle_blocked and d.get('kb', 0) > CONFIG['juggle_light_min_kb']:
                other.vy = CONFIG['juggle_light_up']
            f.energy = min(ENERGY_MAX, f.energy + ENERGY_HIT)
        other.energy = min(ENERGY_MAX, other.energy + ENERGY_HIT * CONFIG['energy_defender_hit'])

        # 命中顿帧（hit-stop）：由主循环读取 g.hitstop 暂停双方推进
        g.hitstop = CONFIG['hitstop']

        n = min(9, d['dmg']) + 7
        spawn_sparks(g, other.x - f.dir * 8, other.y - 64, f.defd['color'], n)
        spawn_ring(g, other.x - f.dir * 8, other.y - 64,
                   f.defd['color'], big=(dmg >= 13 or kind == 'super'))
        g.events.append({'t': 'spark', 'x': other.x - f.dir * 8, 'y': other.y - 64,
                         'c': f.defd['color'], 'n': n})

        big = dmg >= 13 or kind == 'super'
        if kind == 'super':
            color = (255, 210, 77)
        elif big:
            color = (255, 154, 77)
        else:
            color = (255, 255, 255)
        g.events.append({'t': 'text', 'x': other.x, 'y': other.y - 128,
                         's': str(dmg), 'c': color, 'z': 27 if big else 19})

        g.shake = max(g.shake, 14 if kind == 'super' else (7 if d['dmg'] >= 11 else 4))
        g.sfx.play('super' if kind == 'super' else ('hit2' if big else 'hit1'))
        f.x += f.dir * 16

        if other.hp <= 0:
            other.hp = 0.0
            knockout(f, other, g)

# --- 模块级动作包装（方法 -> 自由函数，供 update_fighter 调用） ---
def start_attack(f, idx=0):
    f.start_attack(idx)


def start_skill(f, g):
    f.start_skill(g)


def start_super(f, g):
    f.start_super(g)


def apply_physics(f, other, dt):
    f.apply_physics(other, dt)


def update_act(f, other, g, dt):
    f.update_act(other, g, dt)


def hit_test(att, other, d, kind, range_, g, full=False):
    att.hit_test(other, d, kind, range_, g, full=full)


def deal_hit(att, other, d, kind, g):
    att.deal_hit(other, d, kind, g)


# ---------------------------------------------------------------------------
# 回合 / 战斗流程（按 knockout / end_round / time_up / start_round 还原）
# ---------------------------------------------------------------------------
def knockout(winner, loser, g):
    loser.state = 'ko'
    loser.ko_t = 0.0
    loser.vx = winner.dir * 270
    loser.vy = 430
    loser.facing_lock = True
    loser.act = None
    winner.state = 'win'
    winner.win_t = 0.0
    winner.facing_lock = True
    winner.act = None
    g.shake = 18
    g.sfx.play('ko')
    end_round(winner.id, True, g)


def end_round(wid, ko, g):
    if wid >= 0:
        g.wins[wid] += 1
        w = g.fighters[wid]
        l = g.fighters[1 - wid]
        if ko:
            w.state = 'win'
            w.win_t = 0.0
            w.facing_lock = True
            l.state = 'ko'
        else:
            w.state = 'win'
            w.win_t = 0.0
            w.facing_lock = True
            l.state = 'idle'
            l.act = None
            l.vx = 0.0
            l.facing_lock = False
    g.round_end = {'t': 0.0, 'wid': wid, 'ko': ko}
    g.sfx.stop_bgm()



def time_up(g):
    f0, f1 = g.fighters
    if f0.hp == f1.hp:
        end_round(-1, False, g)
    elif f0.hp > f1.hp:
        end_round(0, False, g)
    else:
        end_round(1, False, g)


def start_round(g, n):
    g.round = n
    g.time = ROUND_TIME
    g.round_end = None
    g.projs = []
    g.parts = []
    g.floats = []
    g.ghosts = []
    g.intro = 1.5
    for f in g.fighters:
        f.reset_round()
    g.sfx.start_bgm()


# --- 特效 / 投影（按 spawn_sparks / add_ghost / update_fx / update_projs 还原） ---
def spawn_sparks(g, x, y, color, n=7):
    for _ in range(n):
        a = rnd(0, math.pi * 2)
        sp = rnd(70, 430)
        g.parts.append({
            'x': x, 'y': y,
            'vx': math.cos(a) * sp,
            'vy': math.sin(a) * sp - 140,
            't': 0.0, 'life': rnd(0.22, 0.5),
            'color': color, 'size': rnd(2, 4.5),
        })


def spawn_ring(g, x, y, color, big=False):
    """命中冲击环：扩散圆环，随时间放大并淡出。"""
    g.parts.append({
        'kind': 'ring', 'x': x, 'y': y,
        't': 0.0, 'life': 0.28 if big else 0.18,
        'color': color, 'r0': 6.0, 'r1': 46.0 if big else 26.0,
    })


def add_ghost(g, f, n=1):
    for i in range(n):
        g.ghosts.append({
            'x': f.x, 'y': f.y, 'dir': f.dir, 'fid': f.id,
            't': 0.0, 'life': 0.4 + i * 0.03,
        })


def update_fx(g, dt):
    for p in g.parts:
        p['t'] += dt
        if p.get('kind') == 'ring':
            continue
        p['x'] += p['vx'] * dt
        p['y'] += p['vy'] * dt
        p['vy'] += 620 * dt
    g.parts = [p for p in g.parts if p['t'] < p['life']]

    for fl in g.floats:
        fl['t'] += dt
        fl['y'] -= 42 * dt
    g.floats = [fl for fl in g.floats if fl['t'] < fl['life']]

    for gh in g.ghosts:
        gh['t'] += dt
    g.ghosts = [gh for gh in g.ghosts if gh['t'] < gh['life']]

    g.shake = max(0.0, g.shake - 46 * dt)


def update_projs(g, dt):
    for i in range(len(g.projs) - 1, -1, -1):
        p = g.projs[i]
        p['x'] += p['vx'] * dt
        p['y'] += p.get('vy', 0.0) * dt
        p['t'] += dt
        p['life'] -= dt

        if p['life'] <= 0 or p['x'] < 56 or p['x'] > W - 56 or p['y'] > H + 40:
            del g.projs[i]
            continue

        tgt = g.fighters[1 - p['from']]
        if abs(tgt.x - p['x']) >= 42:
            continue
        if abs(tgt.y - 58 - p['y']) >= 52:
            continue

        del g.projs[i]
        if tgt.state in ('ko', 'win'):
            continue
        deal_hit(g.fighters[p['from']], tgt,
                 {'dmg': p['dmg'], 'kb': p['kb'], 'stun': p['stun']},
                 'skill', g)


# --- 输入（按 keyboard_input / net_input / ai_input 与键位映射还原） ---
def keyboard_input(k):
    return {
        'left': k['L'], 'right': k['R'], 'jump': k['J'], 'guard': k['G'],
        'down': k.get('D', False),
        'atk': k['A'], 'skill': k['K'], 'super': k['S'],
    }


def net_input(f, g=None):
    # C1 固定输入延迟：把最新远端 mask 压入延迟缓冲，取出 delay 帧之前的 mask 执行。
    # 缓冲不足（开局）时用最近一帧，避免开局空输入。
    delay = max(0, int(CONFIG.get('net_input_delay', 2)))
    f.net_delay_buf.append(f.net_mask)
    if len(f.net_delay_buf) > delay + 1:
        f.net_delay_buf.pop(0)
    # 缓冲尚未攒满延迟帧（开局）时用最新 mask，避免首帧空窗；攒满后取 delay 帧前的旧 mask
    if delay > 0 and len(f.net_delay_buf) > delay:
        mask = f.net_delay_buf[-(delay + 1)]
    else:
        mask = f.net_delay_buf[-1] if f.net_delay_buf else 0
    prev = f.net_prev
    f.net_prev = mask

    def held(bit):
        return bool(mask & bit)

    def edge(bit):
        return bool(mask & bit) and not (prev & bit)

    return {
        'left': held(1), 'right': held(2), 'jump': edge(4), 'guard': held(8),
        'down': held(128),
        'atk': edge(16), 'skill': edge(32), 'super': edge(64),
    }


def input_p1():
    return {
        'left': held(pygame.K_a), 'right': held(pygame.K_d),
        'jump': edge(pygame.K_w), 'guard': held(pygame.K_s),
        'down': held(pygame.K_s),
        'atk': edge(pygame.K_j), 'skill': edge(pygame.K_k),
        'super': edge(pygame.K_l),
    }


def input_p2():
    return {
        'left': held(pygame.K_LEFT), 'right': held(pygame.K_RIGHT),
        'jump': edge(pygame.K_UP), 'guard': held(pygame.K_DOWN),
        'down': held(pygame.K_DOWN),
        'atk': edge(pygame.K_1), 'skill': edge(pygame.K_2),
        'super': edge(pygame.K_3),
    }


def input_scheme(g):
    if g.kb_scheme == 'arrow':
        return input_p2()
    return input_p1()


def ai_input(f, g):
    other = g.fighters[1 - f.id]
    lv = AI_LEVELS[clamp(f.ai_diff, 0, 2)]
    f.ai_t -= 1 / FRAME_RATE
    dx = other.x - f.x
    absd = abs(dx)
    d = 1 if dx >= 0 else -1

    left = right = guard = down = False
    atk = skill = super_ = jump = False

    # 反应延迟：困难档反应更快，简单档更慢（折算秒）
    react = rnd(*lv['re'])

    # 对手是否处于出手/硬直状态（供防守与反击判断）
    opp_busy = other.state in ('attack', 'skill', 'super', 'hit', 'break', 'down')
    opp_close = absd < lv['close']

    # 多因子打分：候选动作按距离/血量/能量/对方状态加权
    scores = {'approach': 0.0, 'attack': 0.0, 'skill': 0.0,
              'super': 0.0, 'guard': 0.0, 'jump': 0.0}

    # B3 择策略：对手持续防守时，近身投技/跳压破防；对手倒地时压制起身
    opp_guard = other.state == 'guard'
    opp_down = other.state in ('down', 'break')
    has_grab = f.defd['skill'].get('kind') == 'grab'

    if absd > lv['gap']:
        scores['approach'] += (absd - lv['gap']) / 120.0
    if opp_close:
        scores['attack'] += lv['atk'] * 1.2
        if other.state == 'hit':
            scores['attack'] += 0.5  # 追击受击目标
    # 逼防择：对手蹲/站防时，高难度 AI 用投技破防（grab 角色优先技能），否则跳压换段
    if opp_guard and opp_close:
        if has_grab and f.energy >= f.defd['skill']['energy']:
            scores['skill'] += lv['skill'] * 1.1
        scores['jump'] += lv['jump'] * 0.55  # 跳压绕过正面防守
    # 倒地/破防压制：起身前贴近，倾向普攻或跳压
    if opp_down and opp_close:
        scores['attack'] += lv['atk'] * 0.7
        scores['jump'] += lv['jump'] * 0.3
    # 连段择：对手硬直/浮空时，高难度 AI 接技能或必杀补段，形成连段
    if other.state == 'hit' and opp_close:
        juggle = other.juggle
        scores['skill'] += lv['skill'] * (0.6 if juggle < 2 else 0.2)
        scores['super'] += lv['super'] * 0.5
    if other.state == 'hit' and not other.on_ground:
        scores['attack'] += 0.4  # 浮空追打倾向
    if f.energy >= SKILL_ENERGY_COST and f.energy < ENERGY_MAX and opp_close:
        scores['skill'] += lv['skill']
    if f.energy >= ENERGY_MAX:
        scores['super'] += lv['super'] + (0.4 if opp_close else 0.0)
    if opp_busy and opp_close:
        scores['guard'] += lv['guard']
        # 对手大招/突进时倾向后跳或跳开
        if other.state in ('skill', 'super'):
            scores['jump'] += lv['jump'] * 0.8
    if not opp_close and absd < 150:
        scores['jump'] += lv['jump'] * 0.4
    # 血量劣势更偏进攻，血量优势偏稳守
    if f.hp < other.hp:
        scores['attack'] += 0.25
    else:
        scores['guard'] += 0.15

    # 选最高分动作
    best = max(scores, key=lambda k: scores[k])

    if f.state == 'idle' and f.ai_t <= 0:
        f.ai_t = react
        # 阈值过滤：分数不足则保持接近
        if scores[best] < 0.2:
            f.ai_plan = 'approach'
        else:
            f.ai_plan = best
        if f.ai_plan == 'guard':
            f.ai_guard_t = rnd(0.35, 0.9)

    if f.state == 'guard':
        f.ai_guard_t -= 1 / FRAME_RATE
        if f.ai_guard_t <= 0:
            f.ai_plan = 'approach'

    if f.ai_plan in ('approach', 'attack', 'super', 'skill'):
        if absd > lv['gap']:
            right = d > 0
            left = d < 0
    if f.ai_plan == 'guard':
        guard = True
        # 高难度 AI 防守时倾向蹲防以挡上段（kago/iron 等重装尤甚）
        down = lv['guard'] > 0.8

    if f.state == 'idle' and f.ai_act_done:
        if f.ai_plan == 'attack' and f.on_ground:
            atk = True
            f.ai_act_done = False
        elif f.ai_plan == 'skill' and f.on_ground:
            skill = True
            f.ai_act_done = False
        elif f.ai_plan == 'super' and f.on_ground:
            super_ = True
            f.ai_act_done = False
        elif f.ai_plan == 'jump' and f.on_ground:
            jump = True
            f.ai_act_done = False

    if f.state == 'idle':
        f.ai_act_done = True

    return {
        'left': left, 'right': right, 'jump': jump, 'guard': guard,
        'down': down,
        'atk': atk, 'skill': skill, 'super': super_,
    }


def update_fighter(f, other, g, dt, inp):
    f.anim += dt
    f.flash = max(0.0, f.flash - dt * 5)
    f.def_buff_t = max(0.0, f.def_buff_t - dt)
    # 预输入缓冲衰减（帧数折算秒）
    frame = 1 / FRAME_RATE
    f.buf_atk = max(0, f.buf_atk - 1)
    f.buf_skill = max(0, f.buf_skill - 1)
    f.buf_super = max(0, f.buf_super - 1)
    f.buf_jump = max(0, f.buf_jump - 1)
    # 连段计时：超时清空连击数与累计伤害
    if f.combo_t > 0:
        f.combo_t -= dt
        if f.combo_t <= 0:
            f.combo = 0
            f.hit_dmg = 0.0
    # 防御值站立缓慢回复
    if f.on_ground and f.state not in ('guard', 'break'):
        f.guard_gauge = min(CONFIG['guard_gauge_max'],
                            f.guard_gauge + CONFIG['guard_block_recover'] * dt)
    if f.state in ('ko', 'win'):
        f.energy = min(ENERGY_MAX, f.energy + ENERGY_REG * dt)
    else:
        # 站立/战斗过程中能量随时间缓慢回复
        f.energy = min(ENERGY_MAX, f.energy + ENERGY_REG * CONFIG['energy_reg_combat'] * dt)
    f.trail_hp -= dt * CONFIG['trail_hp_decay']
    if f.trail_hp < f.hp:
        f.trail_hp = f.hp

    if f.state == 'ko':
        f.ko_t += dt
        f.x += f.vx * dt
        f.y = min(GROUND, f.y + f.vy * dt)
        f.vy += GRAV * dt
        return

    if f.state == 'win':
        f.win_t += dt
        return

    # 破防硬直：不能行动，结束后回 idle
    if f.state == 'break':
        f.break_t -= dt
        f.x += f.vx * dt
        f.vy += GRAV * dt
        f.y = min(GROUND, f.y + f.vy * dt)
        if f.y >= GROUND:
            f.y = GROUND
            f.vy = 0.0
            f.on_ground = True
        clamp_wall(f)
        if f.break_t <= 0:
            f.state = 'idle'
            f.vx = 0.0
        return

    if f.state == 'hit':
        f.hitstun -= dt
        # A8 受身（tech）：浮空/受击窗口内按跳可快速受身，缩短剩余硬直
        if f.tech_t > 0:
            f.tech_t -= dt
            if inp.get('jump') and not f.tech_used:
                f.tech_used = True
                f.hitstun *= CONFIG.get('tech_stun_save', 0.6)
                f.vy = CONFIG['tech_launch_vy']
                f.on_ground = False
                f.down_t = 0.0
                g.events.append({'t': 'text', 'x': f.x, 'y': f.y - 130,
                                 's': '受身!', 'c': (170, 220, 255), 'z': 20})
                g.sfx.play('jump')
        f.x += f.vx * dt
        f.vy += GRAV * dt
        f.y = min(GROUND, f.y + f.vy * dt)
        if f.y >= GROUND:
            was_air = not f.on_ground
            f.y = GROUND
            f.vy = 0.0
            f.on_ground = True
            f.juggle = 0
            # 浮空被击落：落地后进入短暂倒地，起身再回可行动
            if was_air:
                f.down_t = CONFIG.get('down_stun', 0.4)
        clamp_wall(f)
        if f.down_t > 0:
            f.state = 'down'
            f.down_t -= dt
            return
        # 仍在空中时保留受击状态直到落地；落地且硬直结束才回 idle
        if f.on_ground and f.hitstun <= 0:
            f.state = 'idle'
            f.vx = 0.0
        return

    if f.state == 'down':
        # 倒地硬直：不可行动；受身窗口内按跳可提前起身（每段倒地限一次）
        f.down_t -= dt
        if f.tech_t > 0:
            f.tech_t -= dt
            if inp.get('jump') and not f.tech_used:
                f.tech_used = True
                f.down_t = 0.0
                f.vy = CONFIG['tech_stand_vy']
                f.on_ground = False
                g.events.append({'t': 'text', 'x': f.x, 'y': f.y - 130,
                                 's': '受身起身!', 'c': (170, 220, 255), 'z': 20})
                g.sfx.play('jump')
        f.vx *= 0.8
        f.x += f.vx * dt
        clamp_wall(f)
        if f.down_t <= 0:
            f.state = 'idle'
            f.vx = 0.0
        return

    if f.state in ('attack', 'skill', 'super'):
        update_act(f, other, g, dt)
        return

    # 自由移动
    mx = (1 if inp['right'] else 0) - (1 if inp['left'] else 0)
    record_dir_input(f, inp, dt)

    if not f.facing_lock:
        f.dir = 1 if other.x >= f.x else -1

    # 拆投指令：站立/防守近身时按下普攻或技能，作为可被投技判定相碰的拆投输入
    f.throw_tech = bool(inp['atk'] or inp['skill']) and f.on_ground
    if f.throw_tech:
        f.throw_tech_hold = True
        f.throw_tech_t = CONFIG.get('throw_tech_window', 0.16)
    elif f.throw_tech_t > 0:
        f.throw_tech_t -= dt
        if f.throw_tech_t <= 0:
            f.throw_tech_hold = False

    # 边沿动作写入缓冲（未到可行动状态时保留 N 帧）
    if inp['jump']:
        f.buf_jump = CONFIG['input_buffer_frames']
    if inp['atk']:
        f.buf_atk = CONFIG['input_buffer_frames']
    if inp['skill']:
        f.buf_skill = CONFIG['input_buffer_frames']
    if inp['super']:
        f.buf_super = CONFIG['input_buffer_frames']

    if f.buf_jump and f.on_ground and not inp['guard']:
        f.vy = abs(f.defd['jump'])
        f.on_ground = False
        f.buf_jump = 0
        g.sfx.play('jump')

    # 蹲防：按住防守 + 下方向 → 蹲防（克制上段）；否则站防
    f.crouch = bool(inp['guard'] and inp.get('down', False))
    if inp['guard'] and f.on_ground:
        if f.state != 'guard':
            f.guard_t = 0.0
            f.guard_pressed = True
        f.state = 'guard'
        f.guard_t += dt
        # 防守边沿窗口随时间收敛，超出后不再算刚按下
        if f.guard_t > CONFIG['perfect_guard_window']:
            f.guard_pressed = False
        f.perfect = False
        mx *= 0.22
        f.vx = 0.0
    elif f.state == 'guard':
        f.state = 'idle'
        f.guard_t = 0.0
        f.guard_pressed = False

    if f.buf_atk:
        if start_attack(f, 0):
            f.buf_atk = 0
    if f.buf_skill:
        if start_skill(f, g):
            f.buf_skill = 0
    if f.buf_super:
        if start_super(f, g):
            f.buf_super = 0
    if f.state in ('attack', 'skill', 'super'):
        f.buf_atk = 0

    if f.state in ('attack', 'skill', 'super'):
        apply_physics(f, other, dt)
        return

    if not f.on_ground:
        f.state = 'jump'
        f.vx = mx * f.defd['speed']
        apply_physics(f, other, dt)
        return
    elif f.state == 'guard':
        f.vx = 0.0
    else:
        f.vx = mx * f.defd['speed']
        f.state = 'walk' if mx != 0 else 'idle'

    apply_physics(f, other, dt)


def fighter_pose(f):
    if f.state == 'ko':
        return 'ko'
    if f.state == 'win':
        return 'win'
    if f.state == 'hit':
        return 'hit'
    if f.state == 'break':
        return 'hit'
    if f.state == 'down':
        return 'ko'
    if f.state == 'guard':
        return 'guard'
    if f.state == 'attack':
        return 'attack'
    if f.state == 'skill':
        return 'skill'
    if f.state == 'super':
        return 'super'
    if not f.on_ground:
        return 'jump'
    if f.state == 'walk' or abs(f.vx) > 1:
        return 'walk'
    return 'idle'


def reset_train_dummy(g):
    """训练场：把 AI 对手复位到中距离满血，便于反复练习连段；不影响玩家。"""
    if g.mode != 'train':
        return
    d = g.fighters[1]
    d.hp = float(d.defd['hp'])
    d.trail_hp = d.hp
    d.state = 'idle'
    d.act = None
    d.vx = 0.0
    d.vy = 0.0
    d.y = GROUND
    d.on_ground = True
    d.x = clamp(g.fighters[0].x + 120, 120, W - 120)
    d.dir = -1
    d.combo = 0
    d.combo_t = 0.0
    d.hit_dmg = 0.0
    d.guard_gauge = CONFIG['guard_gauge_max']
    d.flash = 0.0
    d.break_t = 0.0
    d.hitstun = 0.0


def update_fight(g, dt):
    g.events = []

    if g.intro > 0:
        g.intro -= dt
        if g.intro <= 0.85 and g.intro + dt > 0.85:
            g.sfx.play('fight')

    if g.round_end:
        g.round_end['t'] += dt
        if g.round_end['t'] > 2.5:
            if any(g.wins):
                g.state = 'match_end'
                g.end_t = 0.0
            else:
                start_round(g, g.round + 1)
        return

    g.time -= dt
    if g.time <= 0:
        g.time = 0
        time_up(g)
        return

    f0, f1 = g.fighters

    # 命中顿帧：hitstop 期间冻结战斗推进（特效/粒子仍走），营造打击停顿
    if g.hitstop > 0:
        g.hitstop -= dt
        update_fx(g, dt)
        return

    if f0.ai:
        inp0 = ai_input(f0, g)
    elif g.net_mode == 'host' or g.mode == 'train':
        inp0 = input_scheme(g)
    else:
        inp0 = input_p1()

    if g.net_mode == 'host':
        inp1 = net_input(f1, g)
    elif f1.ai:
        inp1 = ai_input(f1, g)
    else:
        inp1 = input_p2()

    try:
        update_fighter(f0, f1, g, dt, inp0)
    except Exception as e:
        _warn('update_fighter P1 兜底复位: %r' % e)
        f0.state = 'idle'; f0.act = None; f0.vx = 0.0
    try:
        update_fighter(f1, f0, g, dt, inp1)
    except Exception as e:
        _warn('update_fighter P2 兜底复位: %r' % e)
        f1.state = 'idle'; f1.act = None; f1.vx = 0.0
    update_projs(g, dt)
    update_fx(g, dt)
    g.push_snapshot()

    # 训练场：对手倒地/被 KO 后自动复位，便于持续练习
    if g.mode == 'train' and (f1.state == 'ko' or f1.hp <= 0):
        reset_train_dummy(g)

    # D5 训练场：无限能量开关下玩家侧能量始终满，便于反复练习必杀/连段
    if g.mode == 'train' and g.train_inf_energy:
        f0.energy = ENERGY_MAX

    # D5 训练场：累计本段对训练靶造成的伤害（对手受击累计），复位时清零
    g.train_combo_dmg = f1.hit_dmg


# ---------------------------------------------------------------------------
# Game：战斗 + 界面总状态（__init__ / to_state_dict 按反汇编还原）
# ---------------------------------------------------------------------------
class Game:
    def __init__(self):
        self.sfx = Sfx()
        self.state = 'menu'
        self.mode = 'local'
        self.fighters = [Fighter(0, 'rex'), Fighter(1, 'zero')]
        self.pick = [0, 1]
        self.ready = [False, False]
        self.wins = [0, 0]
        self.round = 1
        self.time = ROUND_TIME
        self.intro = 0.0
        self.round_end = None
        self.end_t = 0.0
        self.projs = []
        self.parts = []
        self.floats = []
        self.ghosts = []
        self.events = []
        self.shake = 0.0
        self.hitstop = 0.0
        self.menu_idx = 0
        self.menu_kb_lock = 0.0
        self.title_t = 0.0
        self.notice = None
        self.notice_t = 0.0
        self.net = None
        self.net_mode = 'local'
        self.debug = False
        # D5 训练场辅助：无限能量开关、本段连段累计伤害、帧表查看开关
        self.train_inf_energy = False
        self.train_show_frame = False
        self.train_combo_dmg = 0.0
        # C2 回滚预留：最近 N 帧状态快照环形缓冲（输入预测/重模拟的桩位，本地可存取）
        self.snapshots = []
        self.snap_cap = int(CONFIG.get('rollback_snapshots', 12))
        self.host_ip = LOOPBACK_IP
        self.ip_buf = IP_PREFIX_HINT
        self.kb_scheme = 'wasd'
        self.ai_diff = 1
        self.diff_idx = 1
        self.kmap0 = None
        self.kmap1 = None

    def push_snapshot(self):
        """C2 桩位：把当前确定性状态压入环形快照缓冲，供回滚重模拟取用。"""
        if self.snap_cap <= 0:
            return
        snap = {'round': self.round, 'time': fx2(self.time),
                'wins': list(self.wins), 'f': [
                    {'x': fx(f.x), 'y': fx(f.y), 'dir': f.dir, 'hp': fx(f.hp),
                     'energy': fx(f.energy), 'state': f.state,
                     'hitstun': fx2(f.hitstun), 'on_g': f.on_ground,
                     'combo': f.combo, 'juggle': f.juggle}
                    for f in self.fighters]}
        self.snapshots.append(snap)
        if len(self.snapshots) > self.snap_cap:
            self.snapshots.pop(0)

    def latest_snapshot(self):
        return self.snapshots[-1] if self.snapshots else None

    def to_state_dict(self):
        fs = []
        for f in self.fighters:
            act = f.act
            fs.append({
                'x': fx(f.x), 'y': fx(f.y), 'dir': f.dir,
                'hp': fx(f.hp), 'trail': fx(f.trail_hp),
                'energy': fx(f.energy), 'state': f.state,
                'act_k': act['kind'] if act else None,
                'act_t': fx2(act['t']) if act else 0,
                'act_dur': fx2(act['dur']) if act else 0,
                'chain': f.chain, 'hitstun': fx2(f.hitstun),
                'on_g': f.on_ground, 'ko_t': fx2(f.ko_t),
                'win_t': fx2(f.win_t), 'flash': fx2(f.flash),
                'anim': fx2(f.anim), 'pose': f.pose,
                'def_buff': fx2(f.def_buff_t), 'def_id': f.def_id,
                'gauge': fx(f.guard_gauge), 'combo': f.combo,
                'combo_t': fx2(f.combo_t), 'juggle': f.juggle,
                'break_t': fx2(f.break_t), 'crouch': f.crouch,
                'hit_dmg': fx(f.hit_dmg), 'perfect': f.perfect_flash,
                'down_t': fx2(f.down_t), 'tech_t': fx2(f.tech_t),
                'tech_used': f.tech_used, 'combo_hit': f.combo_hit,
            })
        return {
            't': fx2(self.time), 'round': self.round, 'state': self.state,
            'wins': self.wins, 'intro': fx2(self.intro),
            'round_end': self.round_end, 'match_end': self.state == 'match_end',
            'end_t': fx2(self.end_t), 'f': fs, 'ev': self.events,
        }


# --- 菜单 / 房间 / 选角 / 结算等交互（按对应 update_* 反汇编还原） ---
def draw_select_tip(surf, def_id, px, py):
    d = FIGHTERS[def_id]
    att = d['attacks']
    lines = []

    nm = font(19, True).render(d['name'], True, d['color'])
    sub = font(13, True).render('· %s' % d['sub'], True, (200, 210, 235))
    lines.append((nm, sub))

    stat = font(12).render('血量 100 · 速度 %d · 普攻伤害 %d/%d/%d' % (
        d['speed'], att[0]['dmg'], att[1]['dmg'], att[2]['dmg']),
        True, (159, 178, 216))
    lines.append((stat, None))
    lines.append(None)

    sk_h = font(14, True).render('技能「%s」' % SKILL_NAMES[def_id], True, d['color'])
    sk_n = font(12, True).render(dmg_note(d['skill']['kind'], d['skill']['dmg'], False),
                                 True, (255, 220, 130))
    lines.append((sk_h, sk_n))
    lines.append((font(12).render(SKILL_DESC[def_id], True, (175, 188, 225)), None))

    sp_h = font(14, True).render('必杀「%s」' % SUPER_NAMES[def_id], True, d['color'])
    sp_n = font(12, True).render(dmg_note(d['super']['kind'], d['super']['dmg'], True),
                                 True, (255, 220, 130))
    lines.append((sp_h, sp_n))
    lines.append((font(12).render(SUPER_DESC[def_id], True, (175, 188, 225)), None))

    lines.append((font(11).render('对局中：K 技能 · L 必杀（能量满时释放）',
                                   True, (140, 152, 190)), None))

    panel = pygame.Surface((SELECT_TIP_W, SELECT_TIP_H), pygame.SRCALPHA)
    pygame.draw.rect(panel, (16, 18, 30, 242), panel.get_rect(), border_radius=14)
    pygame.draw.rect(panel, d['color'], panel.get_rect(), 2, 14)

    y = 10
    for line in lines:
        if line is None:
            pygame.draw.line(panel, (60, 66, 96), (12, y - 8),
                             (SELECT_TIP_W - 12, y - 8), 1)
            y += 24
            continue
        left, right = line
        panel.blit(left, (14, y))
        if right is not None:
            panel.blit(right, (SELECT_TIP_W - 14 - right.get_width(), y))
        y += 24
    surf.blit(panel, (px, py))


def update_train_diff(g):
    if edge(pygame.K_LEFT) or edge(pygame.K_a) or edge(pygame.K_UP) or edge(pygame.K_w):
        g.diff_idx = (g.diff_idx - 1) % 3
        g.sfx.play('select')
    if edge(pygame.K_RIGHT) or edge(pygame.K_d) or edge(pygame.K_DOWN) or edge(pygame.K_s):
        g.diff_idx = (g.diff_idx + 1) % 3
        g.sfx.play('select')

    cw, ch, gap = 220, 200, 24
    x0 = (W - 3 * cw - 2 * gap) / 2
    hovered = False
    for i in range(3):
        rect = pygame.Rect(x0 + i * (cw + gap), 180, cw, ch)
        if rect.collidepoint(mouse_pos):
            hovered = True
            if g.diff_idx != i:
                g.diff_idx = i
                g.sfx.play('select')

    confirm = edge(pygame.K_RETURN) or edge(pygame.K_SPACE) or (mouse_down and hovered)
    if confirm:
        g.ai_diff = g.diff_idx
        g.mode = 'train'
        g.net_mode = 'local'
        g.pick = [0, 1]
        g.ready = [False, False]
        g.state = 'select'
        g.sfx.play('confirm')

    if edge(pygame.K_ESCAPE):
        g.state = 'menu'
        g.sfx.play('cancel')
    return True


def font(size, bold=False):
    """按缓存取字体，优先 Windows 中雅黑/黑体，失败回退默认字体。"""
    key = (size, bold)
    if key not in _FONTS:
        f = None
        for p in _FONT_PATHS:
            try:
                f = pygame.font.Font(p, size)
                break
            except Exception:
                pass
        if f is None:
            f = pygame.font.Font(None, size)
        if bold:
            try:
                f.set_bold(True)
            except Exception:
                pass
        _FONTS[key] = f
    return _FONTS[key]


def limb(surf, x1, y1, x2, y2, w, color):
    pygame.draw.line(surf, color, (int(x1), int(y1)), (int(x2), int(y2)),
                     max(1, int(w)))


def neon_sign(surf, x, y, text, color):
    img = font(30, True).render(text, True, color)
    glow = pygame.Surface((img.get_width() + 20, img.get_height() + 20),
                           pygame.SRCALPHA)
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
        glow.blit(img, (10 + dx, 10 + dy))
    surf.blit(glow, (x - img.get_width() / 2 - 10, y - img.get_height() / 2 - 10))
    surf.blit(img, (x - img.get_width() / 2, y - img.get_height() / 2))


def _dim(surf, a):
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    ov.fill((5, 8, 18, a))
    surf.blit(ov, (0, 0))


def draw_scene(surf, t, focus=0.0):
    # D6 视差：远近楼层随对局焦点水平偏移，远层偏移小、近层偏移大
    far_off = int(focus * 0.12)
    near_off = int(focus * 0.28)
    # 夜空纵向渐变
    for i in range(H):
        t0 = i / H
        r = int(lerp(10, 28, t0))
        g0 = int(lerp(14, 36, t0))
        b0 = int(lerp(36, 74, t0))
        pygame.draw.line(surf, (r, g0, b0), (0, i), (W, i))

    # 闪烁星点
    for i in range(70):
        sx = int(i * 149.7 % W)
        sy = int(i * 83.9 % 250)
        tw = 0.25 + 0.55 * abs(math.sin(t * 0.0012 + i * 1.7))
        pygame.draw.rect(surf, (223, 231, 255), (sx, sy, 2, 2))

    # 月亮 + 光晕
    pygame.draw.circle(surf, (238, 242, 255), (812, 84), 24)
    moon_halo = pygame.Surface((100, 100), pygame.SRCALPHA)
    pygame.draw.circle(moon_halo, (238, 242, 255, 45), (50, 50), 40)
    surf.blit(moon_halo, (762, 34))

    far = [(0, 190, 60), (96, 150, 80), (188, 210, 48), (250, 170, 70),
           (330, 200, 55), (420, 150, 85), (520, 190, 60), (610, 160, 75),
           (700, 205, 50), (780, 170, 65), (870, 190, 60), (930, 160, 70)]
    for b in far:
        pygame.draw.rect(surf, (17, 22, 49), (b[0] - far_off, b[1], b[2], H - b[1]))

    near = [(-30, 240, 120), (110, 300, 90), (240, 250, 110), (390, 310, 85),
            (500, 260, 100), (620, 300, 95), (750, 240, 115), (870, 290, 95),
            (950, 255, 90)]
    for b in near:
        pygame.draw.rect(surf, (24, 32, 66), (b[0] - near_off, b[1], b[2], H - b[1]))

    # 近处楼宇亮窗（每 26px 一格，(x+y) 模 3 为 0 点亮）
    for b in near:
        wy = b[1] + 16
        while wy < GROUND - 14:
            wx = b[0] + 12 - near_off
            while wx < b[0] + b[2] - 16:
                if (int(wx) // 26 + int(wy) // 26) % 3 == 0:
                    pygame.draw.rect(surf, (255, 200, 90), (int(wx), int(wy), 8, 11))
                wx += 26
            wy += 26

    neon_sign(surf, 140, 152, 'FIGHT!', (255, 77, 109))
    neon_sign(surf, 690, 132, 'DUEL', (77, 210, 255))

    # 两侧街灯
    for lx in (90, 870):
        pygame.draw.line(surf, (42, 49, 80), (lx, 200), (lx, GROUND), 5)
        pygame.draw.rect(surf, (42, 49, 80),
                         (lx - 34, 190, 68, 12), border_radius=4)
        pygame.draw.circle(surf, (255, 220, 140), (lx, 196), 7)
        halo = pygame.Surface((60, 60), pygame.SRCALPHA)
        pygame.draw.circle(halo, (255, 220, 140, 30), (30, 30), 24)
        surf.blit(halo, (lx - 30, 166))

    # 地面
    pygame.draw.rect(surf, (14, 18, 32), (0, GROUND, W, 82))
    pygame.draw.rect(surf, (21, 26, 46), (0, GROUND, W, 8))
    pygame.draw.line(surf, (120, 140, 200), (0, GROUND + 42), (W, GROUND + 42), 2)
    pygame.draw.rect(surf, (60, 70, 110), (56, GROUND - 4, W - 112, 4))


def _pose_offsets(f, pr, anim, scale=1.0):
    """按姿态求解四肢/头/髋部相对脚底中心的偏移（按反汇编姿态表还原）。"""
    act = f.act
    k = act['kind'] if act else 'a1'
    bob = 0.0
    hip = -36.0 * scale
    armF = (12, -50)
    armB = (-12, -46)
    legF = (7, -16)
    legB = (-7, -14)
    head = (1, -72)
    pose = f.pose

    if pose == 'idle':
        bob = math.sin(anim * 7) * 1.4
        armF, armB = (12, -52), (-13, -44)
    elif pose == 'walk':
        bob = math.sin(anim * 11) * 2
        sw = math.sin(anim * 11) * 6
        armF = (9 + sw, -50)
        armB = (-10 - sw, -46)
        legF = (6 + sw, -16)
        legB = (-6 - sw, -16)
    elif pose == 'jump':
        legF, legB = (7, -8), (-7, -8)
        armF, armB = (11, -46), (-13, -42)
    elif pose == 'guard':
        armF, armB = (12, -58), (-10, -58)
    elif pose == 'hit':
        head = (-5, -70)
        armF, armB = (-16, -46), (-20, -38)
        legF, legB = (-9, -14), (4, -16)
    elif pose == 'attack':
        bob = math.sin(anim * 20)
        if k == 'a1':
            armF = (-4, -48) if pr < 0.3 else ((36, -54) if pr < 0.65 else (14, -50))
        elif k == 'a2':
            armF = (4, -42) if pr < 0.3 else ((14, -70) if pr < 0.65 else (8, -52))
        else:
            armF = (2, -48) if pr < 0.3 else ((30, -44) if pr < 0.65 else (10, -50))
    elif pose == 'skill':
        armF, armB = (24, -52), (-6, -52)
    elif pose == 'super':
        bob = math.sin(anim * 24) * 2
        armF, armB = (18, -64), (-12, -60)
    elif pose == 'win':
        bob = math.sin(anim * 14) * 4
        armF, armB = (13, -84), (-13, -80)
    elif pose == 'ko':
        legF, legB = (6, -16), (-6, -16)
        armF, armB = (10, -50), (-10, -50)
        head = (1, -74)

    if bob:
        legF = (legF[0], legF[1] + bob)
        legB = (legB[0], legB[1] - bob)
        hip += bob
    return {'bob': bob, 'hip': hip, 'armF': armF, 'armB': armB,
            'legF': legF, 'legB': legB, 'head': head}


def _draw_body(surf, f, p, pr, anim, skin, col, col2, body_w, leg_col, arm_col,
               head_r=12, head_y=-72, hair='long', deco=None):
    save = surf
    flip = f.dir < 0

    def X(x):
        return -x if flip else x

    cx, cy = f.x, f.y
    hw = body_w / 2
    pose = _pose_offsets(f, pr, anim)
    hip = pose['hip']
    armF, armB = pose['armF'], pose['armB']
    legF, legB = pose['legF'], pose['legB']
    head = pose['head']

    # 后腿 / 前腿
    limb(surf, cx + X(-5), cy + hip, cx + X(legB[0]), cy + legB[1], 8, leg_col)
    limb(surf, cx + X(5), cy + hip, cx + X(legF[0]), cy + legF[1], 8, leg_col)
    pygame.draw.rect(surf, (23, 27, 42),
                     (int(cx + X(legF[0]) - 5), int(cy + legF[1] - 5), 11, 7),
                     border_radius=2)
    pygame.draw.rect(surf, (23, 27, 42),
                     (int(cx + X(legB[0]) - 5), int(cy + legB[1] - 5), 11, 7),
                     border_radius=2)

    # 躯干
    pygame.draw.rect(surf, col,
                     (int(cx + X(-hw)), int(cy + hip - 24), body_w, 26),
                     border_radius=6)
    pygame.draw.rect(surf, col2,
                     (int(cx + X(-hw)), int(cy + hip - 9), body_w, 4),
                     border_radius=2)

    # 后臂 / 前臂
    limb(surf, cx + X(-7), cy + hip - 18, cx + X(armB[0]), cy + armB[1], 7, arm_col)
    limb(surf, cx + X(7), cy + hip - 20, cx + X(armF[0]), cy + armF[1], 8, arm_col)
    pygame.draw.circle(surf, col2, (int(cx + X(armF[0])), int(cy + armF[1])), 10)
    pygame.draw.circle(surf, col, (int(cx + X(armB[0])), int(cy + armB[1])), 9)

    # 头
    hx, hy = int(cx + X(head[0])), int(cy + head[1])
    pygame.draw.circle(surf, skin, (hx, hy), head_r)
    pygame.draw.arc(surf, col, (hx - head_r, hy - head_r, head_r * 2, head_r * 2),
                     0.95 * math.pi, 2.05 * math.pi, head_r)

    # 发型装饰
    if hair == 'long':
        pts = quad_points((hx - 2, hy - 8), (hx - 14, hy - 2 + math.sin(anim * 7) * 2),
                          (hx - 20, hy + 8 + math.sin(anim * 7) * 4))
        pygame.draw.lines(surf, col, False, pts, 3)
    elif hair == 'hood':
        pygame.draw.arc(surf, col, (hx - 14, hy - 10, 28, 26), 0, math.pi * 2.5, 5)
    elif hair == 'bald':
        pygame.draw.arc(surf, (235, 220, 200), (hx - 8, hy - 9, 16, 16),
                        0, math.pi * 1.5, 3)
    elif hair == 'spike':
        for i in range(5):
            pygame.draw.line(surf, col2,
                             (hx - 6 + i * 3, hy - head_r),
                             (hx - 8 + i * 3, hy - head_r - 8), 3)

    # 身体装饰
    if deco == 'blade':
        swx, swy = cx + X(armF[0] + 26), cy + armF[1] - 10
        pygame.draw.line(surf, (220, 232, 255), (swx, swy),
                         (swx + X(22), swy - 30), 3)
        pygame.draw.line(surf, (140, 180, 255), (swx, swy),
                         (swx + X(16), swy - 22), 2)
    elif deco == 'fist':
        pygame.draw.rect(surf, (92, 78, 52),
                         (int(cx + X(-hw - 4)), int(cy + hip - 26), 8, 14),
                         border_radius=3)
        pygame.draw.rect(surf, (92, 78, 52),
                         (int(cx + X(hw - 4)), int(cy + hip - 26), 8, 14),
                         border_radius=3)
    elif deco == 'bands':
        pygame.draw.rect(surf, p['accent'],
                         (int(cx + X(-hw)), int(cy + hip - 16), body_w, 3),
                         border_radius=1)
    elif deco == 'bolt':
        for i in range(3):
            bx = cx + X(-hw - 4 + i * 4)
            pygame.draw.lines(surf, (255, 250, 200), False,
                              [(bx, int(cy + hip - 21 + i * 2)),
                               (bx + 5, int(cy + hip - 17 + i * 2)),
                               (bx + 1, int(cy + hip - 12 + i * 2))], 1)

    # KO 倒地旋转
    if f.pose == 'ko':
        rot = min(1.0, f.ko_t * 5) * math.pi / 2 * (1 if f.dir > 0 else -1)
        crop = pygame.Surface((100, 118), pygame.SRCALPHA)
        crop.blit(surf, (0, 0),
                  (int(f.x - 50), int(f.y - 118), 100, 118))
        rot_s = pygame.transform.rotate(crop, math.degrees(rot))
        surf.blit(rot_s, (int(f.x - rot_s.get_width() / 2),
                          int(f.y - rot_s.get_height() / 2) + 20))

    # 受击白闪
    if f.flash > 0.15:
        flash_s = pygame.Surface((save.get_width(), save.get_height()),
                                 pygame.SRCALPHA)
        flash_s.fill((255, 255, 255, int(140 * min(1, f.flash))))
        save.blit(flash_s, (0, 0))


def draw_rex(surf, f):
    act = f.act
    t = act['t'] if act else 0.0
    dur = act['dur'] if act else 1.0
    pr = clamp(t / dur, 0, 1) if dur else 0.0
    anim = f.anim
    col, col2 = f.defd['color'], f.defd['color2']
    skin = f.defd['skin']
    p = {'w': 26, 'leg': (52, 46, 28), 'arm': (74, 62, 40), 'skin': skin,
         'hair': 'helm', 'deco': 'fist', 'accent': (255, 220, 130)}
    _draw_body(surf, f, p, pr, anim, skin, col, col2, 26,
               (52, 46, 28), (74, 62, 40), head_r=12, hair='helm', deco='fist')


def draw_zero(surf, f):
    act = f.act
    t = act['t'] if act else 0.0
    dur = act['dur'] if act else 1.0
    pr = clamp(t / dur, 0, 1) if dur else 0.0
    anim = f.anim
    col, col2 = f.defd['color'], f.defd['color2']
    skin = f.defd['skin']
    p = {'w': 20, 'leg': (40, 36, 64), 'arm': (50, 44, 80), 'skin': skin,
         'hair': 'hood', 'deco': 'scarf', 'accent': (220, 160, 255)}
    _draw_body(surf, f, p, pr, anim, skin, col, col2, 20,
               (40, 36, 64), (50, 44, 80), head_r=11, hair='hood', deco='scarf')


def draw_generic(surf, f, p):
    act = f.act
    t = act['t'] if act else 0.0
    dur = act['dur'] if act else 1.0
    pr = clamp(t / dur, 0, 1) if dur else 0.0
    anim = f.anim
    col, col2 = f.defd['color'], f.defd['color2']
    skin = p['skin']
    _draw_body(surf, f, p, pr, anim, skin, col, col2, p['w'],
               tuple(p['leg']), tuple(p['arm']), head_r=11,
               hair=p['hair'], deco=p['deco'])


def _draw_fighter_raw(surf, f):
    if f.def_id == 'rex':
        draw_rex(surf, f)
    elif f.def_id == 'zero':
        draw_zero(surf, f)
    else:
        draw_generic(surf, f, GEN[f.def_id])


def draw_fighter(surf, f):
    tmp = pygame.Surface((200, 220), pygame.SRCALPHA)
    f2 = copy.copy(f)
    f2.x, f2.y = 100, 195
    _draw_fighter_raw(tmp, f2)
    scaled = pygame.transform.smoothscale(
        tmp, (int(200 * FIG_SCALE), int(220 * FIG_SCALE)))
    surf.blit(scaled, (f.x - 100 * FIG_SCALE, f.y - 195 * FIG_SCALE))

    if f.def_buff_t > 0:
        a = min(1.0, f.def_buff_t)
        halo = pygame.Surface((150, 180), pygame.SRCALPHA)
        pygame.draw.ellipse(halo, (255, 210, 90, int(75 * a)),
                             (0, 30, 150, 118), 4)
        pygame.draw.ellipse(halo, (255, 240, 180, int(45 * a)),
                             (12, 50, 126, 96), 2)
        surf.blit(halo, (f.x - 75, f.y - 150))


def draw_ghost(surf, gh, def_id):
    gf = Fighter(0, def_id)
    gf.x = gh['x']
    gf.y = gh['y']
    gf.dir = gh['dir']
    gf.pose = 'idle'
    gf.anim = gh['t'] * 3
    a = max(0.0, 1 - gh['t'] / gh['life']) * 0.38
    tmp = pygame.Surface((W, H), pygame.SRCALPHA)
    draw_fighter(tmp, gf)
    tmp.set_alpha(int(255 * a))
    surf.blit(tmp, (0, 0))


def draw_fx(surf, g):
    for p in g.parts:
        a = max(0.0, 1 - p['t'] / p['life'])
        if p.get('kind') == 'ring':
            r = p['r0'] + (p['r1'] - p['r0']) * (1 - a)
            col = (p['color'][0], p['color'][1], p['color'][2], int(220 * a))
            pygame.draw.circle(surf, col, (int(p['x']), int(p['y'])), int(r), 3)
            continue
        col = (p['color'][0], p['color'][1], p['color'][2], int(255 * a))
        pygame.draw.rect(surf, col[:3],
                         (int(p['x'] - p['size'] / 2), int(p['y'] - p['size'] / 2),
                          int(p['size']), int(p['size'])))
    for fl in g.floats:
        a = max(0.0, 1 - fl['t'] / fl['life'])
        img = font(fl['z'], True).render(fl['s'], True, fl['c'])
        img.set_alpha(int(255 * a))
        surf.blit(img, (int(fl['x'] - img.get_width() / 2),
                        int(fl['y'] - img.get_height() / 2)))
    for p in g.projs:
        pc = p.get('color', (255, 240, 180))
        pygame.draw.circle(surf, pc, (int(p['x']), int(p['y'])), 20, 3)
        pygame.draw.circle(surf, (255, 150, 80), (int(p['x']), int(p['y'])), 12, 2)


def draw_train_panel(surf, g):
    """D5 训练场辅助浮层：无限能量/连段伤害/当前角色招式帧表。"""
    if g.mode != 'train' or not g.train_show_frame:
        return
    f = g.fighters[0]
    panel = pygame.Surface((300, 190), pygame.SRCALPHA)
    panel.fill((4, 7, 16, 170))
    surf.blit(panel, (12, 170))
    y = 178
    head = font(13, True).render('练习帧表  (T 关闭)', True, GOLD)
    surf.blit(head, (20, y)); y += 20
    flags = '无限能量:%s  本段伤害:%d' % ('开' if g.train_inf_energy else '关',
                                        int(g.train_combo_dmg))
    surf.blit(font(12).render(flags, True, (210, 220, 240)), (20, y)); y += 18
    rows = [('普攻1', f.defd['attacks'][0]), ('普攻2', f.defd['attacks'][1]),
            ('普攻3', f.defd['attacks'][2]), ('技能', f.defd['skill']),
            ('必杀', f.defd['super'])]
    for label, d in rows:
        surf.blit(font(11).render(
            '%s  dmg=%s  startup=%.0f active=%.0f recovery=%.0f' % (
                label, d.get('dmg', 0),
                d.get('startup', 0) * FRAME_RATE, d.get('active', 0) * FRAME_RATE,
                d.get('recovery', 0) * FRAME_RATE), True, (180, 196, 225)),
            (20, y))
        y += 16


def draw_debug_panel(surf, g):
    """A1 帧数据调试面板（F3 切换）：展示双方状态、当前招式帧段与判定窗口。"""
    if not g.debug:
        return
    panel = pygame.Surface((W, H), pygame.SRCALPHA)
    panel.fill((4, 7, 16, 150))
    surf.blit(panel, (0, 0))
    y = 12
    head = font(14, True).render('FRAME DATA  (F3 关闭)', True, GOLD)
    surf.blit(head, (12, y)); y += 22
    for i, f in enumerate(g.fighters):
        col = P1C if i == 0 else P2C
        tag = 'P1' if i == 0 else 'P2'
        lines = ['%s %s  state=%s  on_ground=%s  hp=%.0f  energy=%.0f' % (
            tag, f.defd['name'], f.state, f.on_ground, f.hp, f.energy)]
        a = f.act
        if a:
            d = a['def']
            fr = 60.0
            lines.append('  招式 %s  kind=%s  t=%.2fs (%.0f帧)' % (
                a['kind'], d.get('kind', '-'), a['t'], a['t'] * fr))
            lines.append('  startup=%.0f  active=%.0f  recovery=%.0f 帧 | on_block=%s on_hit=%s' % (
                d.get('startup', 0) * fr, d.get('active', 0) * fr,
                d.get('recovery', 0) * fr, d.get('on_block', '-'), d.get('on_hit', '-')))
            lines.append('  判定窗口 [%.0f, %.0f] 帧  hitzone=%s  range=%s  dmg=%s' % (
                a['active0'] * fr, a['active1'] * fr,
                d.get('hitzone', '-'), d.get('range', '-'), d.get('dmg', '-')))
        else:
            lines.append('  无出招  vx=%.0f vy=%.0f guard=%.0f combo=%d juggle=%d' % (
                f.vx, f.vy, f.guard_gauge, f.combo, f.juggle))
        for ln in lines:
            img = font(12).render(ln, True, col)
            surf.blit(img, (12, y)); y += 17
        y += 4
    img = font(11).render('缓冲 atk=%d skill=%d super=%d jump=%d | 顿帧=%.3f' % (
        g.fighters[0].buf_atk, g.fighters[0].buf_skill, g.fighters[0].buf_super,
        g.fighters[0].buf_jump, g.hitstop), True, (160, 172, 205))
    surf.blit(img, (12, y))


def draw_hud(surf, g):
    for i, f in enumerate(g.fighters):
        right = i == 1
        x0 = W - 404 if right else 24
        c = P1C if i == 0 else P2C

        img = font(17, True).render(f.defd['name'], True, c)
        if right:
            surf.blit(img, (x0 + 380 - img.get_width(), 12))
        else:
            surf.blit(img, (x0 + 12, 12))

        # 血条底 / 残影血 / 当前血
        pygame.draw.rect(surf, (16, 21, 40), (x0, 38, 380, 20), border_radius=10)
        pygame.draw.rect(surf, (96, 104, 130), (x0, 38, 380, 20), 1, 10)
        tw = 380 * f.trail_hp / f.defd['hp']
        if tw > 0:
            tx = x0 + 380 - tw if right else x0
            pygame.draw.rect(surf, (232, 237, 255), (tx, 38, tw, 20), border_radius=10)
        hpw = 380 * f.hp / f.defd['hp']
        if hpw > 0:
            col = (255, 90, 77) if i == 0 else (77, 210, 255)
            hx = x0 + 380 - hpw if right else x0
            pygame.draw.rect(surf, col, (hx, 38, hpw, 20), border_radius=10)

        # 胜场圆点
        for r in range(ROUNDS):
            won = g.wins[i] > r
            cc = c if won else (70, 78, 110)
            dx = x0 + 366 - r * 20 if right else x0 + 14 + r * 20
            pygame.draw.circle(surf, cc, (dx, 66), 5)

        # 能量条
        pygame.draw.rect(surf, (16, 21, 40), (x0, 74, 180, 9), border_radius=4)
        ew = 180 * f.energy / ENERGY_MAX
        if ew > 0:
            full = f.energy >= ENERGY_MAX - 0.5
            col = GOLD if full else (255, 194, 77)
            ex = x0 + 380 - ew if right else x0
            pygame.draw.rect(surf, col, (ex, 74, ew, 9), border_radius=4)

        # 防御值条（破防槽）
        gw = 180 * f.guard_gauge / CONFIG['guard_gauge_max']
        if gw > 0:
            gcol = (120, 200, 255) if f.guard_gauge > 30 else (255, 120, 120)
            gx = x0 + 380 - gw if right else x0
            pygame.draw.rect(surf, gcol, (gx, 88, gw, 5), border_radius=3)

    # 连击计数（受击方身上累计，展示攻击者视角）
    for i, f in enumerate(g.fighters):
        if f.combo >= 2:
            col = P1C if i == 0 else P2C
            cx = W - 150 if i == 1 else 150
            tag = '%d Hits' % f.combo
            img = font(26, True).render(tag, True, col)
            surf.blit(img, (cx, 110))
            if f.hit_dmg > 0:
                dmg = font(13).render('伤害 %d' % int(f.hit_dmg), True, (210, 220, 240))
                surf.blit(dmg, (cx, 140))

    # 中央计时
    img = font(30, True).render(str(max(0, int(math.ceil(g.time)))), True,
                                 (238, 242, 255))
    surf.blit(img, (centerx(img), 22))

    # 开场回合提示
    if g.intro > 0:
        label = 'ROUND %d' % g.round if g.intro > 0.85 else 'FIGHT!'
        img = font(54, True).render(label, True, GOLD)
        surf.blit(img, (centerx(img), 158))

    if g.state in ('fight', 'match_end'):
        img = font(12).render('Esc 退出对局', True, (140, 150, 185))
        surf.blit(img, (W - img.get_width() - 10, H - 22))
        if g.net_mode != 'local':
            sch = 'WASD' if g.kb_scheme == 'wasd' else '方向键'
            img = font(12).render('F2 键位:' + sch, True, (140, 150, 185))
            surf.blit(img, (W - img.get_width() - 10, H - 38))

    draw_debug_panel(surf, g)
    draw_train_panel(surf, g)


def draw_overlay(surf, g):
    if g.round_end and g.state != 'match_end':
        t = g.round_end['t']
        if t > 0.4:
            a = min(1.0, (t - 0.4) * 2)
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((5, 8, 18, int(140.25 * a)))
            surf.blit(ov, (0, 0))

            wid = g.round_end['wid']
            txt, col = '平局', (207, 216, 234)
            if wid == 0:
                txt, col = 'P1 胜利', RED
            elif wid == 1:
                txt, col = 'P2 胜利', CYAN
            img = font(64, True).render(txt, True, col)
            surf.blit(img, (centerx(img), H / 2 - 70))
            img2 = font(24).render('局分  %d : %d' % (g.wins[0], g.wins[1]),
                                   True, (174, 185, 216))
            surf.blit(img2, (centerx(img2), H / 2 + 12))

    if g.state == 'match_end':
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((5, 8, 18, 185))
        surf.blit(ov, (0, 0))

        wid = 0 if g.wins[0] >= ROUNDS else 1
        col = RED if wid == 0 else CYAN
        img = font(76, True).render('P%d 获胜' % (wid + 1), True, col)
        surf.blit(img, (centerx(img), H / 2 - 95))
        img2 = font(26).render('总比分  %d : %d' % (g.wins[0], g.wins[1]),
                               True, (223, 231, 255))
        surf.blit(img2, (centerx(img2), H / 2 - 15))

        if g.net_mode == 'host':
            hint = 'Enter 再来一局 · R 重新选人 · Esc 结束对战'
        elif g.net_mode == 'client':
            hint = '等待房主操作… 按 Esc 退出房间'
        else:
            hint = 'Enter 再来一局 · R 重新选人 · Esc 回主菜单'
        img3 = font(18).render(hint, True, (159, 178, 216))
        surf.blit(img3, (centerx(img3), H / 2 + 38))


def draw_title(surf, g):
    draw_scene(surf, pygame.time.get_ticks())
    _dim(surf, 115)

    d1 = Fighter(0, 'rex')
    d2 = Fighter(1, 'zero')
    d1.x = W / 2 - 170
    d2.x = W / 2 + 170
    d1.anim = g.title_t
    d2.anim = g.title_t
    d1.pose = 'idle'
    d2.pose = 'idle'
    draw_fighter(surf, d1)
    draw_fighter(surf, d2)

    img = font(92, True).render('街头对决', True, RED)
    surf.blit(img, (centerx(img), 92))
    img = font(26, True).render('STREET DUEL', True, CYAN)
    surf.blit(img, (centerx(img), 178))

    items = ['本地双人对战', '匹配训练（AI）', '创建房间（联机）', '加入房间（联机）', '退出游戏']
    for i, it in enumerate(items):
        y = 280 + i * 42
        sel = i == g.menu_idx
        if sel:
            bar = pygame.Surface((320, 36), pygame.SRCALPHA)
            pygame.draw.rect(bar, (255, 214, 90, 52), bar.get_rect(),
                             border_radius=18)
            surf.blit(bar, (W / 2 - 160, y - 3))
        col = GOLD if sel else (207, 216, 234)
        img = font(24, True).render(('> ' if sel else '  ') + it, True, col)
        surf.blit(img, (centerx(img), y))

    img = font(16).render('鼠标点击选择 · ↑/↓ 或 W/S 选择 · Enter 确认 · F11 全屏',
                          True, (159, 178, 216))
    surf.blit(img, (centerx(img), H - 38))


def draw_room_host(surf, g):
    draw_scene(surf, pygame.time.get_ticks())
    _dim(surf, 150)

    img = font(40, True).render('创建房间', True, GOLD)
    surf.blit(img, (centerx(img), 110))

    ips = '  '.join(lan_ips())
    img = font(24, True).render('本机局域网 IP：', True, (207, 216, 234))
    surf.blit(img, (centerx(img), 190))
    img = font(26, True).render(ips, True, CYAN)
    surf.blit(img, (centerx(img), 224))

    port = g.net.port if g.net else PORT_BASE
    img = font(18).render('端口：%d（朋友加入时如失败，请检查防火墙放行）' % port,
                          True, (159, 178, 216))
    surf.blit(img, (centerx(img), 276))

    dots = '.' * (1 + int(g.title_t * 2) % 3)
    img = font(30, True).render('等待对手加入' + dots, True, CYAN)
    surf.blit(img, (centerx(img), 340))

    img = font(16).render('按 Esc 取消', True, (159, 178, 216))
    surf.blit(img, (centerx(img), H - 40))


def draw_room_client(surf, g):
    draw_scene(surf, pygame.time.get_ticks())
    _dim(surf, 150)

    img = font(40, True).render('加入房间', True, GOLD)
    surf.blit(img, (centerx(img), 110))
    img = font(20).render('输入房主电脑的局域网 IP，例如 192.168.1.100',
                          True, (207, 216, 234))
    surf.blit(img, (centerx(img), 200))

    box = pygame.Rect(W / 2 - 210, 244, 420, 48)
    pygame.draw.rect(surf, (16, 21, 40), box, border_radius=8)
    pygame.draw.rect(surf, CYAN, box, 2, 8)

    caret = '|' if int(g.title_t * 2) % 2 == 0 else ''
    ip_txt = g.ip_buf + caret
    img = font(26, True).render(ip_txt, True, (238, 242, 255))
    surf.blit(img, (box.x + 12, box.y + 8))

    img = font(16).render('Enter 连接 · 退格删除 · Esc 返回',
                          True, (159, 178, 216))
    surf.blit(img, (centerx(img), H - 40))


def draw_train_diff(surf, g):
    draw_scene(surf, pygame.time.get_ticks())
    _dim(surf, 130)

    img = font(46, True).render('匹配训练', True, (238, 242, 255))
    surf.blit(img, (centerx(img), 70))
    img = font(20).render('选择 AI 对手的难度', True, (159, 178, 216))
    surf.blit(img, (centerx(img), 128))

    cw, ch, gap = 220, 200, 24
    x0 = (W - 3 * cw - 2 * gap) / 2
    y0 = 180
    for i in range(3):
        rect = pygame.Rect(x0 + i * (cw + gap), y0, cw, ch)
        sel = i == g.diff_idx
        bg = (30, 34, 58) if sel else (18, 21, 38)
        pygame.draw.rect(surf, bg, rect, border_radius=16)
        border = DIFF_COLOR[i] if sel else (60, 66, 96)
        pygame.draw.rect(surf, border, rect, 3 if sel else 1, 16)

        col = DIFF_COLOR[i] if sel else (207, 216, 234)
        img = font(30, True).render(AI_LEVELS[i]['name'], True, col)
        surf.blit(img, (rect.centerx - img.get_width() / 2, y0 + 28))

        lines = DIFF_DESC[i].split('，')
        ty = y0 + 92
        for ln in lines:
            img = font(14).render(ln, True, (159, 178, 216))
            surf.blit(img, (rect.centerx - img.get_width() / 2, ty))
            ty += 30

        if sel:
            img = font(14, True).render('← 选择 →', True, GOLD)
            surf.blit(img, (rect.centerx - img.get_width() / 2, y0 + 158))

    img = font(16).render('←/→ 或 A/D 选择 · Enter 确认 · Esc 返回',
                          True, (159, 178, 216))
    surf.blit(img, (centerx(img), H - 38))


def draw_select(surf, g):
    draw_scene(surf, pygame.time.get_ticks())
    _dim(surf, 130)

    title = '选择角色（匹配训练）' if g.mode == 'train' else '选择角色'
    img = font(46, True).render(title, True, (238, 242, 255))
    surf.blit(img, (centerx(img), 50))

    cols, rows, cardW, cardH, gapX, gapY = 4, 2, 200, 200, 10, 12
    x0 = (W - cols * cardW - (cols - 1) * gapX) / 2
    y0 = 80

    for idx in range(len(ORDER)):
        c = idx % cols
        r = idx // cols
        x = x0 + c * (cardW + gapX)
        y = y0 + r * (cardH + gapY)
        rect = pygame.Rect(x, y, cardW, cardH)
        pygame.draw.rect(surf, (30, 26, 50), rect, border_radius=12)

        # 归属玩家 / AI 角标
        for p in (0, 1):
            if g.pick[p] != idx:
                continue
            if g.mode == 'train' and p == 1:
                col, label = (160, 200, 255), 'AI'
            else:
                col = RED if p == 0 else CYAN
                label = ('P%d READY' % (p + 1)) if g.ready[p] else ('P%d' % (p + 1))
            pygame.draw.rect(surf, col, rect.inflate(6, 6), 3, 14)
            img = font(15, True).render(label, True, col)
            lx = x + 30 if p == 0 else x + cardW - 30 - img.get_width()
            surf.blit(img, (lx, y + 6))

        # 角色预览
        tmp = pygame.Surface((120, 140), pygame.SRCALPHA)
        ft = Fighter(0, ORDER[idx])
        ft.x, ft.y = 60, 150
        ft.anim = g.title_t
        ft.pose = 'idle'
        draw_fighter(tmp, ft)
        scaled = pygame.transform.smoothscale(tmp, (100, 117))
        surf.blit(scaled, (x + cardW / 2 - 50, y + 10))

        defd = FIGHTERS[ORDER[idx]]
        img = font(16, True).render(defd['name'], True, defd['color'])
        surf.blit(img, (x + cardW / 2 - img.get_width() / 2, y + 130))
        img = font(11).render('%s · 血量%d · 速度%d' % (
            defd['sub'], defd['hp'], defd['speed']), True, (159, 178, 216))
        surf.blit(img, (x + cardW / 2 - img.get_width() / 2, y + 152))
        img = font(11).render('技能:%s' % SKILL_NAMES[ORDER[idx]],
                              True, (207, 216, 234))
        surf.blit(img, (x + cardW / 2 - img.get_width() / 2, y + 170))
        img = font(11).render('必杀:%s' % SUPER_NAMES[ORDER[idx]],
                              True, (207, 216, 234))
        surf.blit(img, (x + cardW / 2 - img.get_width() / 2, y + 186))

    # 悬停高亮 + 提示面板
    mx, my = mouse_pos
    hover = None
    for idx in range(len(ORDER)):
        c = idx % cols
        r = idx // cols
        rect = pygame.Rect(x0 + c * (cardW + gapX), y0 + r * (cardH + gapY),
                           cardW, cardH)
        if rect.collidepoint(mx, my):
            pygame.draw.rect(surf, (255, 255, 255), rect, 2, 12)
            hover = idx

    if hover is not None:
        c = hover % cols
        r = hover // cols
        hx = x0 + c * (cardW + gapX)
        hy = y0 + r * (cardH + gapY)
        px = hx + cardW + 14 if c < 2 else hx - 14 - SELECT_TIP_W
        py = hy + cardH + 10 if r == 0 else hy - 10 - SELECT_TIP_H
        draw_select_tip(surf, ORDER[hover], px, py)

    if g.mode == 'train':
        hint = '鼠标点击卡片选择 · A/D 切换 · J 确认开始 · R 重置 · Esc 返回'
    elif g.net_mode == 'host':
        km = 'A/D 切换 · J 确认' if g.kb_scheme == 'wasd' else '←/→ 切换 · 1 确认'
        sch = 'WASD' if g.kb_scheme == 'wasd' else '方向键'
        wait = '对手已选，等待开始' if g.ready[1] else '等待对手选角…'
        hint = '%s　　R 重置　　F2键位:%s　　%s' % (km, sch, wait)
    elif g.net_mode == 'client':
        km = 'A/D 切换 · J 确认' if g.kb_scheme == 'wasd' else '←/→ 切换 · 1 确认'
        sch = 'WASD' if g.kb_scheme == 'wasd' else '方向键'
        wait = '已发送，等待房主开始…' if g.ready[1] else '请选择你的角色'
        hint = '%s　　R 重置　　F2键位:%s　　%s' % (km, sch, wait)
    else:
        hint = ('鼠标点击卡片选择 · P1：A/D 切换 · J 确认　　'
                'P2：←/→ 切换 · 1 确认　　R 重置')
    img = font(16).render(hint, True, (159, 178, 216))
    surf.blit(img, (centerx(img), H - 28))


def update_room_host(g):
    if not g.net:
        return
    msgs = g.net.poll()
    if msgs is None:
        drop_connection(g, '监听中断，已返回菜单')
        return
    for m in msgs:
        m = net_message(m, NET_MSG_TYPES['room'])
        if m is None:
            continue
        if m['t'] == 'join':
            g.pick = [0, 1]
            g.ready = [False, False]
            g.state = 'select'
            g.sfx.play('confirm')

    if edge(pygame.K_ESCAPE):
        g.net.close()
        g.net = None
        g.mode = 'local'
        g.net_mode = 'local'
        g.state = 'menu'
        g.sfx.play('cancel')


def update_room_client(g):
    if edge(pygame.K_ESCAPE):
        if g.net:
            g.net.close()
            g.net = None
        g.mode = 'local'
        g.net_mode = 'local'
        g.state = 'menu'
        g.sfx.play('cancel')
        return

    if not edge(pygame.K_RETURN):
        return

    ip = g.ip_buf.strip()
    if not ip:
        g.notice = '请输入 IP 地址'
        g.notice_t = 2.5
        return

    g.notice = '正在连接 %s …' % ip
    g.notice_t = 1.5
    try:
        g.net = NetClient(ip)
        g.pick = [0, 1]
        g.ready = [False, False]
        g.state = 'select'
        g.sfx.play('confirm')
        g.notice = None
        g.notice_t = 0.0
    except Exception as e:
        g.notice = '连接失败：%s' % e
        g.notice_t = 3.0


def select_toggle(g, p, card):
    if not g.ready[p]:
        if g.pick[p] != card:
            g.pick[p] = card
            g.sfx.play('select')
            return
        g.ready[p] = True
        g.sfx.play('confirm')
    else:
        g.ready[p] = False
        g.sfx.play('cancel')


def select_mouse(g):
    if not mouse_down:
        return
    mx, my = mouse_pos
    cols, rows, cardW, cardH, gapX, gapY = 4, 2, 200, 200, 10, 12
    x0 = (W - cols * cardW - (cols - 1) * gapX) / 2
    y0 = 80
    for idx in range(len(ORDER)):
        r = idx % cols
        c = idx // cols
        rect = pygame.Rect(x0 + c * (cardW + gapX), y0 + r * (cardH + gapY), cardW, cardH)
        if not rect.collidepoint(mx, my):
            continue
        if g.mode == 'train':
            select_toggle(g, 0, idx)
            if g.ready[0]:
                begin_match(g)
        elif g.net_mode == 'client':
            select_toggle(g, 1, idx)
            if g.ready[1]:
                g.net.send({'t': 'pick', 'p': g.pick[1]})
        elif g.net_mode == 'host':
            select_toggle(g, 0, idx)
        else:
            p = 0 if mx < W / 2 else 1
            select_toggle(g, p, idx)
        return


def update_select(g, dt):
    select_mouse(g)

    if g.mode == 'train':
        if edge(pygame.K_a) or edge(pygame.K_d):
            g.pick[0] = (g.pick[0] + 1) % len(ORDER)
            g.ready[0] = False
            g.sfx.play('select')
        if edge(pygame.K_j):
            g.ready[0] = True
            g.sfx.play('confirm')
        if edge(pygame.K_r):
            g.ready[0] = False
            g.sfx.play('cancel')
        if edge(pygame.K_ESCAPE):
            g.state = 'menu'
            g.ready = [False, False]
            g.sfx.play('cancel')
        if g.ready[0]:
            begin_match(g)
        return

    if g.net_mode == 'host':
        sp = scheme_select_press(g)
        if sp['move']:
            g.pick[0] = (g.pick[0] + 1) % len(ORDER)
            g.ready[0] = False
            g.sfx.play('select')
        if sp['confirm']:
            g.ready[0] = True
            g.sfx.play('confirm')
        if edge(pygame.K_r):
            g.ready[0] = False
            g.sfx.play('cancel')
        if edge(pygame.K_F2):
            toggle_scheme(g)
        if edge(pygame.K_ESCAPE):
            g.net.close()
            g.net = None
            g.mode = 'local'
            g.net_mode = 'local'
            g.state = 'menu'
            g.sfx.play('cancel')
            return
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '对手已断开连接')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['select'])
            if m is None:
                continue
            if m['t'] == 'pick':
                g.pick[1] = safe_pick_id(m.get('p'), g.pick[1])
                g.ready[1] = True
                g.sfx.play('confirm')
            elif m['t'] == 'quit':
                drop_connection(g, '对手已退出')
                return
        if g.ready[0] and g.ready[1]:
            begin_match(g)
        return

    if g.net_mode == 'client':
        sp = scheme_select_press(g)
        if sp['move']:
            g.pick[1] = (g.pick[1] + 1) % len(ORDER)
            g.ready[1] = False
            g.sfx.play('select')
        if sp['confirm']:
            g.ready[1] = True
            g.net.send({'t': 'pick', 'p': g.pick[1]})
        if edge(pygame.K_r):
            g.ready[1] = False
            g.sfx.play('cancel')
        if edge(pygame.K_F2):
            toggle_scheme(g)
        if edge(pygame.K_ESCAPE):
            g.net.send({'t': 'quit'})
            drop_connection(g, '已退出房间')
            return
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '与房主的连接已断开')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['select'])
            if m is None:
                continue
            if m['t'] == 'start':
                g.fighters = [
                    Fighter(0, safe_pick_key(m.get('p0'), 'rex')),
                    Fighter(1, safe_pick_key(m.get('p1'), 'zero')),
                ]
                start_round(g, 1)
                g.state = 'fight'
            elif m['t'] == 'toselect':
                g.state = 'select'
                g.ready = [False, False]
            elif m['t'] == 'quit':
                drop_connection(g, '房主已结束游戏')
                return
        return

    # 本地双人
    if edge(pygame.K_a) or edge(pygame.K_d):
        g.pick[0] = (g.pick[0] + 1) % len(ORDER)
        g.ready[0] = False
        g.sfx.play('select')
    if edge(pygame.K_j):
        g.ready[0] = True
        g.sfx.play('confirm')
    if edge(pygame.K_LEFT) or edge(pygame.K_RIGHT):
        g.pick[1] = (g.pick[1] + 1) % len(ORDER)
        g.ready[1] = False
        g.sfx.play('select')
    if edge(pygame.K_1):
        g.ready[1] = True
        g.sfx.play('confirm')
    if edge(pygame.K_r):
        g.ready = [False, False]
        g.sfx.play('cancel')
    if edge(pygame.K_ESCAPE):
        g.state = 'menu'
        g.ready = [False, False]
        g.sfx.play('cancel')
    if g.ready[0] and g.ready[1]:
        begin_match(g)


def update_fight_mode(g, dt):
    if g.net_mode == 'host':
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '对手已断开连接')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['fight'])
            if m is None:
                continue
            if m['t'] == 'in':
                g.fighters[1].net_mask = safe_mask(m.get('k', 0))
            elif m['t'] == 'quit':
                drop_connection(g, '对手已退出')
                return
        if edge(pygame.K_ESCAPE):
            g.net.send({'t': 'quit'})
            drop_connection(g, '已结束联机对战')
            return
        if edge(pygame.K_F2):
            toggle_scheme(g)
        update_fight(g, dt)
        g.net.send_state(g)
        return

    if g.net_mode == 'client':
        if edge(pygame.K_ESCAPE):
            g.net.send({'t': 'quit'})
            drop_connection(g, '已退出房间')
            return
        if edge(pygame.K_F2):
            toggle_scheme(g)
        g.net.send({'t': 'in', 'k': client_input_mask(input_scheme(g))})
        update_fx(g, dt)
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '与房主的连接已断开')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['fight'])
            if m is None:
                continue
            if m['t'] == 'state':
                st = m
                if not isinstance(st.get('f'), list) or not isinstance(st.get('ev'), list):
                    continue
                g.fighters = [dummy_fighter(sd) for sd in st['f']]
                g.round = int(safe_state_num(st.get('round'), 0, ROUNDS, 1))
                g.time = safe_state_num(st.get('time'), 0, ROUND_TIME, ROUND_TIME)
                g.wins = [int(safe_state_num(st['wins'][0], 0, 99, 0)) if isinstance(st.get('wins'), list) and len(st['wins']) > 0 else 0,
                          int(safe_state_num(st['wins'][1], 0, 99, 0)) if isinstance(st.get('wins'), list) and len(st['wins']) > 1 else 0]
                g.intro = safe_state_num(st.get('intro'), 0, 10.0)
                g.round_end = st['round_end'] if isinstance(st.get('round_end'), dict) else g.round_end
                g.end_t = safe_state_num(st.get('end_t'), 0, 10.0)
                if bool(st.get('match_end', False)):
                    g.state = 'match_end'
                consume_events(g, st['ev'])
            elif m['t'] == 'toselect':
                g.state = 'select'
                g.ready = [False, False]
            elif m['t'] == 'start':
                g.fighters = [
                    Fighter(0, safe_pick_key(m.get('p0'), 'rex')),
                    Fighter(1, safe_pick_key(m.get('p1'), 'zero')),
                ]
                start_round(g, 1)
                g.state = 'fight'
            elif m['t'] == 'quit':
                drop_connection(g, '房主已结束游戏')
                return
        return

    if g.mode == 'train' and edge(pygame.K_F2):
        toggle_scheme(g)
    if g.mode == 'train' and edge(pygame.K_r):
        reset_train_dummy(g)
        g.notice = '训练对手已复位'
        g.notice_t = 1.2
    # D5 训练场快捷键：E 无限能量开关，T 帧表查看开关
    if g.mode == 'train' and edge(pygame.K_e):
        g.train_inf_energy = not g.train_inf_energy
        g.notice = '无限能量 %s' % ('开启' if g.train_inf_energy else '关闭')
        g.notice_t = 1.2
    if g.mode == 'train' and edge(pygame.K_t):
        g.train_show_frame = not g.train_show_frame
        g.notice = '帧表 %s' % ('显示' if g.train_show_frame else '隐藏')
        g.notice_t = 1.2
    if edge(pygame.K_ESCAPE):
        g.state = 'menu'
        g.ready = [False, False]
        g.sfx.stop_bgm()
        g.sfx.play('cancel')
        return
    update_fight(g, dt)


def update_match_end(g, dt):
    if g.net_mode == 'host':
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '对手已断开连接')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['end'])
            if m is None:
                continue
            if m['t'] == 'quit':
                drop_connection(g, '对手已退出')
                return
        if edge(pygame.K_RETURN):
            begin_match(g)
            return
        if edge(pygame.K_r):
            g.state = 'select'
            g.ready = [False, False]
            g.net.send({'t': 'toselect'})
            g.sfx.play('confirm')
            return
        if edge(pygame.K_ESCAPE):
            g.net.send({'t': 'quit'})
            drop_connection(g, '已结束联机对战')
            return

    elif g.net_mode == 'client':
        msgs = g.net.poll()
        if msgs is None:
            drop_connection(g, '与房主的连接已断开')
            return
        for m in msgs:
            m = net_message(m, NET_MSG_TYPES['end'])
            if m is None:
                continue
            if m['t'] == 'start':
                g.fighters = [
                    Fighter(0, safe_pick_key(m.get('p0'), 'rex')),
                    Fighter(1, safe_pick_key(m.get('p1'), 'zero')),
                ]
                start_round(g, 1)
                g.state = 'fight'
            elif m['t'] == 'toselect':
                g.state = 'select'
                g.ready = [False, False]
            elif m['t'] == 'quit':
                drop_connection(g, '房主已结束游戏')
                return
        if edge(pygame.K_ESCAPE):
            g.net.send({'t': 'quit'})
            drop_connection(g, '已退出房间')
            return
    else:
        if edge(pygame.K_RETURN):
            begin_match(g)
            return
        if edge(pygame.K_r):
            g.wins = [0, 0]
            g.state = 'select'
            g.ready = [False, False]
            g.sfx.play('confirm')
            return
        if edge(pygame.K_ESCAPE):
            g.state = 'menu'
            g.sfx.play('cancel')
            return


def consume_events(g, evs):
    if not isinstance(evs, list):
        return
    for e in evs:
        if not isinstance(e, dict):
            continue
        et = e.get('t')
        if et == 'text':
            if not all(k in e for k in ('x', 'y', 's', 'c', 'z')):
                continue
            g.floats.append({
                'x': safe_state_num(e['x'], 0, W), 'y': safe_state_num(e['y'], 0, H),
                's': e['s'] if isinstance(e['s'], str) else '',
                'c': tuple(e['c']) if isinstance(e['c'], (list, tuple)) else (255, 255, 255),
                'z': int(safe_state_num(e['z'], 0, 99, 20)), 't': 0.0, 'life': 0.9,
            })
        elif et == 'spark':
            if not all(k in e for k in ('x', 'y', 'c', 'n')):
                continue
            spawn_sparks(g, safe_state_num(e['x'], 0, W), safe_state_num(e['y'], 0, H),
                         tuple(e['c']) if isinstance(e['c'], (list, tuple)) else (255, 255, 255),
                         int(safe_state_num(e['n'], 0, 50, 8)))


def menu_activate(g):
    if g.menu_idx == 0:
        g.mode = 'local'
        g.net_mode = 'local'
        g.pick = [0, 1]
        g.ready = [False, False]
        g.state = 'select'
        g.sfx.play('confirm')
        return True
    if g.menu_idx == 1:
        g.state = 'train_diff'
        g.diff_idx = 1
        g.sfx.play('confirm')
        return True
    if g.menu_idx == 2:
        try:
            g.net = NetHost()
            g.mode = 'host'
            g.net_mode = 'host'
            g.kb_scheme = 'wasd'
            g.state = 'room_host'
            g.sfx.play('confirm')
        except OSError as e:
            g.notice = '创建房间失败：%s' % e
            g.notice_t = 3.0
        return True
    if g.menu_idx == 3:
        g.mode = 'client'
        g.net_mode = 'client'
        g.kb_scheme = 'arrow'
        g.state = 'room_client'
        g.sfx.play('confirm')
        return True
    if g.menu_idx == 4:
        return False
    return False


def update_menu(g):
    if edge(pygame.K_UP) or edge(pygame.K_w):
        g.menu_idx = (g.menu_idx - 1) % 5
        g.menu_kb_lock = 0.6
        g.sfx.play('select')
    if edge(pygame.K_DOWN) or edge(pygame.K_s):
        g.menu_idx = (g.menu_idx + 1) % 5
        g.menu_kb_lock = 0.6
        g.sfx.play('select')

    if g.menu_kb_lock <= 0:
        for i in range(5):
            cx, cy = 500, 280 + i * 42 + 17
            if abs(mouse_pos[0] - cx) < 158 and abs(mouse_pos[1] - cy) < 23:
                if g.menu_idx != i:
                    g.menu_idx = i
                    g.sfx.play('select')
                if mouse_down:
                    return menu_activate(g)
                break

    if edge(pygame.K_RETURN):
        return menu_activate(g)
    return True


def step(g, dt):
    g.menu_kb_lock = max(0.0, g.menu_kb_lock - dt)
    prev = g.state
    if g.state == 'menu':
        running = update_menu(g)
    elif g.state == 'room_host':
        update_room_host(g)
        running = True
    elif g.state == 'room_client':
        update_room_client(g)
        running = True
    elif g.state == 'train_diff':
        update_train_diff(g)
        running = True
    elif g.state == 'select':
        update_select(g, dt)
        running = True
    elif g.state == 'fight':
        update_fight_mode(g, dt)
        running = True
    elif g.state == 'match_end':
        update_match_end(g, dt)
        running = True
    else:
        running = True
    # 离开对局/结算界面时停止 BGM（按 step 反汇编）
    if prev in ('fight', 'match_end') and g.state not in ('fight', 'match_end'):
        g.sfx.stop_bgm()
    return running


# --- 全局按键辅助 ---
keys = {}
pressed = set()
mouse_pos = (0, 0)
mouse_down = False


def held(k):
    return bool(keys[k]) if keys else False


def edge(k):
    return k in pressed


def scheme_select_press(g):
    if g.kb_scheme == 'arrow':
        move = edge(pygame.K_LEFT) or edge(pygame.K_RIGHT)
        confirm = edge(pygame.K_1)
    else:
        move = edge(pygame.K_a) or edge(pygame.K_d)
        confirm = edge(pygame.K_j)
    return {'move': move, 'confirm': confirm}


def toggle_scheme(g):
    g.kb_scheme = 'arrow' if g.kb_scheme == 'wasd' else 'wasd'
    g.notice = '键位已切换：%s' % ('方向键' if g.kb_scheme == 'arrow' else 'WASD')
    g.notice_t = 2.0
    g.sfx.play('select')


def drop_connection(g, msg=''):
    if g.net:
        g.net.close()
        g.net = None
    g.mode = 'local'
    g.net_mode = 'local'
    g.state = 'menu'
    g.notice = msg
    g.notice_t = 3.0


def begin_match(g):
    if g.mode == 'train':
        others = [i for i in range(len(ORDER)) if i != g.pick[0]]
        g.pick[1] = random.choice(others)
        g.fighters = [
            Fighter(0, ORDER[g.pick[0]]),
            Fighter(1, ORDER[g.pick[1]]),
        ]
        g.fighters[1].ai = True
        g.fighters[1].ai_diff = g.ai_diff
    else:
        g.fighters = [
            Fighter(0, ORDER[g.pick[0]]),
            Fighter(1, ORDER[g.pick[1]]),
        ]

    g.wins = [0, 0]
    start_round(g, 1)
    g.state = 'fight'

    if g.net_mode == 'host':
        g.net.send({'t': 'start', 'p0': g.fighters[0].def_id,
                    'p1': g.fighters[1].def_id})


# ---------------------------------------------------------------------------
# 主循环（按 main 反汇编还原：初始化、60fps、事件分发、步进与渲染）
# ---------------------------------------------------------------------------
R_SURF = None


def render(surf, g):
    """分层渲染入口（按 state 分发界面，对局场景叠加角色/特效/HUD/覆盖层）。"""
    R_SURF.fill((10, 13, 19))

    if g.state == 'menu':
        draw_title(R_SURF, g)
    elif g.state == 'room_host':
        draw_room_host(R_SURF, g)
    elif g.state == 'room_client':
        draw_room_client(R_SURF, g)
    elif g.state == 'train_diff':
        draw_train_diff(R_SURF, g)
    elif g.state == 'select':
        draw_select(R_SURF, g)
    else:
        _focus = ((g.fighters[0].x + g.fighters[1].x) / 2.0 - W / 2.0) / W
        draw_scene(R_SURF, pygame.time.get_ticks(), focus=_focus)
        for f in g.fighters:
            f.pose = fighter_pose(f)
        for gh in g.ghosts:
            draw_ghost(R_SURF, gh, g.fighters[gh['fid']].def_id)
        draw_fighter(R_SURF, g.fighters[0])
        draw_fighter(R_SURF, g.fighters[1])
        draw_fx(R_SURF, g)
        draw_hud(R_SURF, g)
        draw_overlay(R_SURF, g)

    if g.notice and g.notice_t > 0:
        img = font(20, True).render(g.notice, True, GOLD)
        R_SURF.blit(img, (centerx(img), 18))

    if g.shake > 0:
        ox = int(rnd(-g.shake, g.shake) * 0.5)
        oy = int(rnd(-g.shake, g.shake) * 0.5)
        surf.blit(R_SURF, (ox, oy))
    else:
        surf.blit(R_SURF, (0, 0))


def main():
    global R_SURF, mouse_pos, mouse_down, keys, pressed
    os.environ.setdefault('SDL_VIDEO_CENTERED', '1')
    pygame.init()
    pygame.key.stop_text_input()
    pygame.display.set_caption('街头对决 Street Duel')
    screen = pygame.display.set_mode((W, H), pygame.RESIZABLE)
    win = screen.get_size()
    fullscreen = False
    clock = pygame.time.Clock()
    g = Game()
    R_SURF = pygame.Surface((W, H))
    running = True

    while running:
        dt = clock.tick(FRAME_RATE) / 1000.0
        dt = min(max(dt, 0.0), 1.0 / 30.0)  # 钳制单帧步长，卡顿掉帧后避免大 dt 位移穿透
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.WINDOWFOCUSLOST:
                pressed.clear()
            elif e.type == pygame.VIDEORESIZE:
                win = (e.w, e.h)
                screen = pygame.display.set_mode(win, pygame.RESIZABLE)
            elif e.type == pygame.MOUSEBUTTONDOWN:
                if e.button == 1:
                    mouse_down = True
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_F11:
                    fullscreen = not fullscreen
                    if fullscreen:
                        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    else:
                        screen = pygame.display.set_mode((W, H), pygame.RESIZABLE)
                    win = screen.get_size()
                pressed.add(e.key)

                if e.key == pygame.K_m:
                    CONFIG['mute'] = not CONFIG['mute']
                    if CONFIG['mute']:
                        g.sfx.stop_bgm()
                    g.notice = '已静音' if CONFIG['mute'] else '声音开启'
                    g.notice_t = 1.6

                # D4 音量档位：N 减一档，B 加一档（0~1，5 档）
                if e.key in (pygame.K_n, pygame.K_b):
                    vol_step = 0.2
                    cur = CONFIG.get('volume', 0.8)
                    cur = cur - vol_step if e.key == pygame.K_n else cur + vol_step
                    g.sfx.set_volume(cur)
                    if CONFIG.get('mute'):
                        CONFIG['mute'] = False
                    g.notice = '音量 %d%%' % int(round(CONFIG['volume'] * 100))
                    g.notice_t = 1.2

                if e.key == pygame.K_F3:
                    g.debug = not g.debug
                    g.notice = '帧数据面板：开' if g.debug else '帧数据面板：关'
                    g.notice_t = 1.2

                if g.state == 'room_client':
                    if e.key == pygame.K_BACKSPACE:
                        g.ip_buf = g.ip_buf[:-1]
                    elif e.key in (pygame.K_KP_PERIOD, pygame.K_PERIOD):
                        if len(g.ip_buf) < IP_MAX_LEN:
                            g.ip_buf += '.'
                    elif pygame.K_KP0 <= e.key <= pygame.K_KP9 and len(g.ip_buf) < IP_MAX_LEN:
                        g.ip_buf += str(e.key - pygame.K_KP0)
            elif e.type == pygame.TEXTINPUT:
                if g.state == 'room_client':
                    for ch in e.text:
                        if len(g.ip_buf) >= IP_MAX_LEN:
                            break
                        if ch in IP_CHARS:
                            g.ip_buf += ch

        keys = pygame.key.get_pressed()

        if g.notice_t > 0:
            g.notice_t -= dt
            if g.notice_t <= 0:
                g.notice = None
        g.title_t += dt

        running = bool(step(g, dt))

        pressed.clear()
        mouse_down = False

        render(R_SURF, g)

        sw, sh = win
        scale = min(sw / W, sh / H)
        dw = max(1, int(W * scale))
        dh = max(1, int(H * scale))

        if (dw, dh) == (W, H):
            mx, my = pygame.mouse.get_pos()
            mouse_pos = (mx, my)
            screen.blit(R_SURF, (0, 0))
        else:
            mx, my = pygame.mouse.get_pos()
            ox = (sw - dw) // 2
            oy = (sh - dh) // 2
            mouse_pos = ((mx - ox) / scale, (my - oy) / scale)
            screen.fill((6, 8, 14))
            screen.blit(pygame.transform.smoothscale(R_SURF, (dw, dh)), (ox, oy))

        pygame.display.flip()

    if g.net:
        g.net.close()
        g.net = None
    pygame.quit()


if __name__ == '__main__':
    main()

