# -*- coding: utf-8 -*-
"""街头对决 综合自检 / 回归 / 冒烟统一入口。

阶段（均可独立选择，默认跑前三个 stub 阶段）：
  preflight  打包前自检：源码语法、关键符号、角色表、配置对齐、Game 实例化
  regression 无头自动化回归：物理/命中/连击/防御/破防/完美格挡/投技/拆投/受身/
             缓冲/帧段/序列化往返/AI/倒地/版边/复合指令/定点化/联机延迟/快照/训练场/帧表
  smoke      stub pygame 下遍历各状态推进、动作特效、渲染抓属性/键/类型错误
  render     真实 pygame（SDL dummy 驱动）无头验收：各状态渲染非全黑 + 60 帧战斗；
             本机未安装 pygame 时自动 SKIP，不计失败
  balance    导出全角色伤害/帧数/能量/离散度基准到 balance_baseline.md
  shots      真实 pygame 导出各状态帧 PNG 到 _src/shots；未装 pygame 自动 SKIP

用法：
    python _src/run_checks.py                 # preflight + regression + smoke
    python _src/run_checks.py --all
    python _src/run_checks.py --regression --render
    python _src/run_checks.py --balance
退出码 0 = 无 FAIL（SKIP 不计失败）；非 0 = 有失败项，明细打印到 stdout。
"""
import argparse
import importlib.util
import io
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'street_duel.py')
CFG = os.path.join(ROOT, 'config.json')
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
BALANCE_MD = os.path.join(SRC_DIR, 'balance_baseline.md')
SHOTS_DIR = os.path.join(SRC_DIR, 'shots')

PASS, FAIL, SKIP = [], [], []


# ---------------------------------------------------------------- 通用断言

def check(name, cond, detail=''):
    if cond:
        PASS.append(name)
        print('  [PASS] %s' % name)
    else:
        FAIL.append('%s | %s' % (name, detail))
        print('  [FAIL] %s | %s' % (name, detail))


def skip(name, why):
    SKIP.append('%s | %s' % (name, why))
    print('  [SKIP] %s | %s' % (name, why))


# ---------------------------------------------------------------- stub pygame

class _Stub:
    """通用桩：任意属性/调用/下标返回桩；布尔为假；支持基本算术不抛异常。"""

    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return _Stub()

    def __getattr__(self, n):
        return _Stub()

    def __setattr__(self, n, v):
        object.__setattr__(self, n, v)

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())

    def __getitem__(self, k):
        return _Stub()

    def __len__(self):
        return 0

    @staticmethod
    def _num(o):
        return 0.0 if isinstance(o, _Stub) else o

    def __mul__(self, o):
        return 0.0
    __rmul__ = __mul__

    def __add__(self, o):
        return self._num(o)
    __radd__ = __add__

    def __sub__(self, o):
        return 0.0
    __rsub__ = __sub__

    def __truediv__(self, o):
        return 1.0
    __rtruediv__ = __truediv__

    def __neg__(self):
        return 0.0

    def __abs__(self):
        return 0.0


_PG_NAMES = (
    'init', 'quit', 'key', 'display', 'event', 'time', 'transform', 'mouse',
    'font', 'draw', 'image', 'mixer', 'Rect', 'Surface', 'RESIZABLE',
    'FULLSCREEN', 'QUIT', 'KEYDOWN', 'KEYUP', 'MOUSEBUTTONDOWN', 'TEXTINPUT',
    'VIDEORESIZE', 'WINDOWFOCUSLOST', 'SRCALPHA', 'K_F11', 'K_ESCAPE',
    'K_RETURN', 'K_SPACE', 'K_r', 'K_j', 'K_k', 'K_l', 'K_a', 'K_d', 'K_s',
    'K_w', 'K_LEFT', 'K_RIGHT', 'K_UP', 'K_DOWN', 'K_1', 'K_2', 'K_3',
    'K_m', 'K_BACKSPACE', 'K_PERIOD', 'K_KP_PERIOD', 'K_KP0', 'K_KP9', 'K_F2',
)


def load_module():
    """注入 stub pygame 后从源码加载 street_duel 模块。"""
    pg = types.ModuleType('pygame')
    for n in _PG_NAMES:
        setattr(pg, n, _Stub())
    for n in ('mixer', 'display', 'key', 'event', 'time', 'transform', 'mouse',
              'font', 'draw', 'image'):
        setattr(pg, n, _Stub())
    pg.mixer = _Stub()
    sys.modules['pygame'] = pg
    spec = importlib.util.spec_from_file_location('street_duel', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def idle_input():
    return {'left': False, 'right': False, 'jump': False, 'guard': False,
            'down': False, 'atk': False, 'skill': False, 'super': False}


# ---------------------------------------------------------------- 阶段一：preflight

def stage_preflight():
    print('\n==== [preflight] 打包前自检 ====')
    import py_compile
    try:
        py_compile.compile(SRC, doraise=True)
        check('源码 py_compile 语法通过', True)
    except Exception as e:
        check('源码 py_compile 语法通过', False, '%s: %s' % (type(e).__name__, e))

    mod = load_module()
    for sym in ('Game', 'Fighter', 'FIGHTERS', 'ORDER', 'CONFIG', 'start_round',
                'update_fight', 'ai_input', 'deal_hit', 'hit_test', 'render',
                'reset_train_dummy', 'spawn_ring', 'clamp_wall'):
        check('符号存在 %s' % sym, hasattr(mod, sym), 'missing')

    check('8 角色齐全', len(mod.ORDER) == 8, 'n=%s' % len(mod.ORDER))
    check('角色表与 ORDER 一致', set(mod.FIGHTERS) == set(mod.ORDER))
    check('版边反弹参数就位', 'wall_bounce' in mod.CONFIG, 'cfg missing')

    try:
        with open(CFG, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        extra = [k for k in data if k not in mod.CONFIG and k not in ('physics', 'energy')]
        check('config.json 可解析且键对齐', isinstance(data, dict) and not extra,
              'extra=%s' % extra)
    except Exception as e:
        check('config.json 可解析且键对齐', False,
              '%s: %s' % (type(e).__name__, e))

    g = mod.Game()
    check('Game 实例化双方存在', len(g.fighters) == 2)
    check('Game 含 debug/hitstop 字段', hasattr(g, 'debug') and hasattr(g, 'hitstop'))
    return mod


# ---------------------------------------------------------------- 阶段二：regression

def stage_regression(mod):
    print('\n==== [regression] 无头自动化回归 ====')
    g = mod.Game()

    check('CONFIG 含机制参数', all(k in mod.CONFIG for k in
          ('input_buffer_frames', 'cancel_window', 'hitstop', 'guard_gauge_max',
           'throw_dmg', 'perfect_guard_window', 'juggle_max')), str(mod.CONFIG))

    f0, f1 = g.fighters

    # 1. 物理：站立角色落地固定地面，不浮空
    f0.state = 'jump'
    f0.y = mod.GROUND - 60
    f0.vy = 200
    f0.on_ground = False
    for _ in range(120):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
    check('物理落地 y=GROUND', abs(f0.y - mod.GROUND) < 0.01, 'y=%s' % f0.y)
    check('落地后 vy=0', abs(f0.vy) < 0.01, 'vy=%s' % f0.vy)

    # 2. 普攻命中扣血
    f1.hp = 100
    f1.state = 'idle'
    f0.x, f1.x = 330, 360
    f0.dir = 1
    f1.dir = -1
    f0.start_attack(0)
    for _ in range(30):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
        mod.update_fighter(f1, f0, g, 1 / 60, idle_input())
    check('普攻命中扣血', f1.hp < 100, 'hp=%s' % round(f1.hp, 1))

    # 3. 能量随时间回复
    f0.energy = 0.0
    for _ in range(60):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
    check('能量随时间回复', f0.energy > 0, 'energy=%s' % round(f0.energy, 2))

    # 4. 连击累计
    f1.hp = 100
    f1.state = 'idle'
    f1.combo = 0
    f1.hit_dmg = 0.0
    f0.x, f1.x = 330, 360
    for _ in range(3):
        f0.start_attack(0)
        for _ in range(20):
            mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
            mod.update_fighter(f1, f0, g, 1 / 60, idle_input())
    check('连击计数累计', f1.combo >= 2, 'combo=%s' % f1.combo)
    check('连段累计伤害>0', f1.hit_dmg > 0, 'dmg=%s' % round(f1.hit_dmg, 1))

    # 5. 防御值：连续格挡消耗
    f1.hp = 100
    f1.state = 'guard'
    f1.guard_gauge = mod.CONFIG['guard_gauge_max']
    f0.x, f1.x = 330, 360
    guard_inp = dict(idle_input()); guard_inp['guard'] = True
    for _ in range(20):
        f0.start_attack(0)
        for _ in range(12):
            mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
            mod.update_fighter(f1, f0, g, 1 / 60, guard_inp)
    check('格挡消耗防御值', f1.guard_gauge < mod.CONFIG['guard_gauge_max'],
          'gauge=%s' % round(f1.guard_gauge, 1))

    # 6. 破防状态
    f1.guard_gauge = 1.0
    f1.state = 'guard'
    f0.start_attack(0)
    for _ in range(15):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
        mod.update_fighter(f1, f0, g, 1 / 60, guard_inp)
    check('破防触发 break 状态', f1.state == 'break', 'state=%s' % f1.state)

    # 6b. 完美格挡
    f1.hp = 100
    f1.guard_gauge = mod.CONFIG['guard_gauge_max']
    f1.state = 'idle'
    f1.break_t = 0.0
    f1.hitstun = 0.0
    f1.act = None
    f1.guard_t = 0.0
    f1.guard_pressed = False
    f1.perfect_flash = False
    f0.state = 'idle'
    f0.act = None
    f0.vx = 0.0
    f0.vy = 0.0
    f0.on_ground = True
    f0.x, f1.x = 330, 360
    f0.start_attack(0)
    gauge_before = f1.guard_gauge
    for _ in range(12):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
        mod.update_fighter(f1, f0, g, 1 / 60, guard_inp)
    check('完美格挡免耗防御值', f1.guard_gauge >= gauge_before - 0.01,
          'gauge=%s' % round(f1.guard_gauge, 1))
    check('完美格挡标记 perfect', f1.perfect_flash, 'perfect=%s' % f1.perfect_flash)

    # 6c. 投技无视格挡
    t0 = mod.Fighter(0, 'kago')
    t1 = mod.Fighter(1, 'zero')
    t0.x, t1.x = 330, 360
    t0.dir, t1.dir = 1, -1
    t0.energy = 80
    t1.hp = 100
    t1.state = 'guard'
    t1.guard_gauge = mod.CONFIG['guard_gauge_max']
    mod.start_skill(t0, g)
    for _ in range(40):
        mod.update_fighter(t0, t1, g, 1 / 60, idle_input())
        mod.update_fighter(t1, t0, g, 1 / 60, guard_inp)
    check('投技无视格挡命中', t1.state == 'hit', 'state=%s' % t1.state)
    check('投技伤害=配置值', 100 - t1.hp == mod.CONFIG['throw_dmg'],
          'dmg=%s' % int(100 - t1.hp))

    # 7. 输入缓冲衰减
    f2 = mod.Fighter(0, 'rex')
    f2.on_ground = False
    f2.vy = 300
    f2.buf_atk = mod.CONFIG['input_buffer_frames']
    for _ in range(10):
        mod.update_fighter(f2, f1, g, 1 / 60, idle_input())
    check('缓冲帧数衰减', f2.buf_atk < mod.CONFIG['input_buffer_frames'],
          'buf=%s' % f2.buf_atk)

    # 8. 帧数据段齐全
    rex = mod.FIGHTERS['rex']
    a0 = rex['attacks'][0]
    check('普攻帧段齐全', all(k in a0 for k in ('startup', 'active', 'recovery',
                                                 'on_block', 'on_hit')), str(a0))
    check('技能帧段齐全', all(k in rex['skill'] for k in
          ('startup', 'active', 'recovery')))

    # 9. 状态序列化往返
    f0.energy = 42.5
    f0.guard_gauge = 66.0
    f0.combo = 3
    f0.hit_dmg = 27.0
    f0.perfect_flash = True
    sd = g.to_state_dict()['f'][0]
    df = mod.dummy_fighter(sd)
    check('往返 hp 一致', abs(df.hp - f0.hp) < 0.1, '%s vs %s' % (df.hp, f0.hp))
    check('往返能量一致', abs(df.energy - 42.5) < 0.1, 'energy=%s' % df.energy)
    check('往返防御值一致', abs(df.guard_gauge - 66.0) < 0.1, 'gauge=%s' % df.guard_gauge)
    check('往返连击一致', df.combo == 3, 'combo=%s' % df.combo)
    check('往返连段伤害一致', abs(df.hit_dmg - 27.0) < 0.1, 'dmg=%s' % df.hit_dmg)
    check('往返完美标记一致', df.perfect_flash is True, 'perfect=%s' % df.perfect_flash)

    # 10. AI 决策
    g.fighters[1].ai = True
    g.fighters[1].ai_diff = 2
    inp = mod.ai_input(g.fighters[1], g)
    check('AI 输入键位齐全', all(k in inp for k in
          ('left', 'right', 'jump', 'guard', 'atk', 'skill', 'super')), str(inp))

    ai = mod.Fighter(0, 'rex')
    ai.ai = True
    ai.ai_diff = 2
    ai.energy = 40
    opp = g.fighters[1]
    opp.state = 'hit'
    opp.on_ground = False
    opp.juggle = 1
    ai.x, opp.x = 330, 350
    ai.dir, opp.dir = 1, -1
    g.fighters[0] = ai
    ai_inp = mod.ai_input(ai, g)
    check('AI 受击择技能候选', ai.ai_plan in ('skill', 'super', 'attack'),
          'plan=%s' % ai.ai_plan)

    # 11. 多角色可实例化
    for rid in mod.ORDER:
        f = mod.Fighter(0, rid)
        check('角色 %s 可实例化' % rid, f.defd['attacks'][0]['dmg'] > 0)

    # 12. 战斗推进 60 帧不抛异常
    g.state = 'fight'
    g.net_mode = 'local'
    ok = True
    try:
        for _ in range(60):
            mod.update_fight(g, 1 / 60)
    except Exception as e:
        ok = False
        check('60 帧战斗推进', False, '%s: %s' % (type(e).__name__, e))
    if ok:
        check('60 帧战斗推进', True)

    # 13. 训练场复位
    g.mode = 'train'
    g.fighters[1].hp = 0.0
    g.fighters[1].state = 'ko'
    mod.reset_train_dummy(g)
    check('训练复位满血', abs(g.fighters[1].hp - g.fighters[1].defd['hp']) < 0.1,
          'hp=%s' % g.fighters[1].hp)
    check('训练复位回地面', g.fighters[1].on_ground and g.fighters[1].state == 'idle',
          'state=%s' % g.fighters[1].state)

    # 14. 受击倒地 -> 起身
    d0 = mod.Fighter(0, 'rex')
    d1 = mod.Fighter(1, 'zero')
    d0.x, d1.x = 330, 360
    d0.dir, d1.dir = 1, -1
    d1.state = 'hit'
    d1.on_ground = False
    d1.vy = 260
    d1.y = mod.GROUND - 80
    d1.hitstun = 0.05
    d1.juggle = 1
    for _ in range(10):
        mod.update_fighter(d1, d0, g, 1 / 60, idle_input())
    check('浮空落地转倒地 down', d1.state in ('down', 'idle'), 'state=%s' % d1.state)
    for _ in range(120):
        mod.update_fighter(d1, d0, g, 1 / 60, idle_input())
    check('倒地后起身回 idle', d1.state == 'idle', 'state=%s' % d1.state)

    # 15. 版边反弹
    w0 = mod.Fighter(0, 'rex')
    w0.x = 78.0
    w0.vx = -300.0
    w0.on_ground = True
    w0.state = 'idle'
    mod.clamp_wall(w0)
    check('左墙钳回边界', abs(w0.x - 78.0) < 0.01, 'x=%s' % w0.x)
    check('贴墙水平速度反向', w0.vx > 0, 'vx=%s' % round(w0.vx, 1))
    w1 = mod.Fighter(1, 'rex')
    w1.x = mod.W - 78.0
    w1.vx = 300.0
    mod.clamp_wall(w1)
    check('右墙钳回边界', abs(w1.x - (mod.W - 78.0)) < 0.01, 'x=%s' % w1.x)
    check('右墙水平速度反向', w1.vx < 0, 'vx=%s' % round(w1.vx, 1))

    # 16. 复合指令
    m0 = mod.Fighter(0, 'rex')
    m0.dir = 1
    mod.CONFIG['simple_motion'] = True
    check('简化模式指令恒命中', mod.motion_has_qcf(m0) is True)
    mod.CONFIG['simple_motion'] = False
    m0.dir_buf = ['R', 'D', 'R']
    check('严格模式前向四分之一圆识别', mod.motion_has_qcf(m0) is True, 'buf=%s' % m0.dir_buf)
    m0.dir_buf = ['R', 'R']
    check('严格模式缺下指令不识别', mod.motion_has_qcf(m0) is False, 'buf=%s' % m0.dir_buf)
    m1 = mod.Fighter(1, 'rex')
    m1.dir = -1
    m1.dir_buf = ['L', 'D', 'L']
    check('严格模式反向角色指令识别', mod.motion_has_qcf(m1) is True, 'buf=%s' % m1.dir_buf)
    mod.CONFIG['simple_motion'] = True

    # 17. 定点化往返无浮点尾差
    c0 = mod.Fighter(0, 'rex')
    c0.x = 333.333333
    c0.y = 458.0000004
    c0.hp = 66.666666
    c0.energy = 42.499999
    c0.guard_gauge = 77.777777
    c0.hit_dmg = 18.888888
    g.fighters[0] = c0
    sd = g.to_state_dict()['f'][0]
    df = mod.dummy_fighter(sd)
    check('定点化位置往返一致', abs(df.x - mod.fx(c0.x)) < 1e-9 and abs(df.y - mod.fx(c0.y)) < 1e-9,
          'x=%s y=%s' % (df.x, df.y))
    check('定点化血量往返一致', abs(df.hp - mod.fx(c0.hp)) < 1e-9, 'hp=%s' % df.hp)
    check('定点化能量往返一致', abs(df.energy - mod.fx(c0.energy)) < 1e-9, 'energy=%s' % df.energy)
    check('定点化防御值往返一致', abs(df.guard_gauge - mod.fx(c0.guard_gauge)) < 1e-9,
          'gauge=%s' % df.guard_gauge)

    # 18. 拆投
    k0 = mod.Fighter(0, 'kago')
    k1 = mod.Fighter(1, 'zero')
    k0.x, k1.x = 330, 360
    k0.dir, k1.dir = 1, -1
    k0.energy = 80
    k1.hp = 100
    k1.state = 'idle'
    k1.on_ground = True
    k1.throw_tech_hold = True
    k1.throw_tech_t = mod.CONFIG['throw_tech_window']
    before = k1.hp
    mod.start_skill(k0, g)
    for _ in range(40):
        mod.update_fighter(k0, k1, g, 1 / 60, idle_input())
        mod.update_fighter(k1, k0, g, 1 / 60, idle_input())
    check('拆投免投技伤害', abs(k1.hp - before) < 0.01, 'hp=%s' % k1.hp)
    check('拆投后未进入受击硬直', k1.state != 'hit', 'state=%s' % k1.state)

    # 19. 受身
    t0 = mod.Fighter(0, 'rex')
    t1 = mod.Fighter(1, 'zero')
    t1.state = 'hit'
    t1.on_ground = False
    t1.vy = 260
    t1.y = mod.GROUND - 80
    t1.hitstun = 0.30
    t1.tech_t = 0.30
    t1.tech_used = False
    tech_inp = dict(idle_input()); tech_inp['jump'] = True
    mod.update_fighter(t1, t0, g, 1 / 60, tech_inp)
    check('受身触发离地', (not t1.on_ground) and t1.vy < 0,
          'on_ground=%s vy=%s' % (t1.on_ground, round(t1.vy, 1)))
    check('受身标记已用', t1.tech_used is True, 'used=%s' % t1.tech_used)
    check('受身缩短剩余硬直', t1.hitstun < 0.30, 'stun=%s' % round(t1.hitstun, 2))

    # 20. 输入延迟缓冲
    d0 = mod.Fighter(0, 'rex')
    d0.net_mask = 1
    mod.CONFIG['net_input_delay'] = 2
    for _ in range(3):
        mod.net_input(d0, g)
    d0.net_mask = 2
    mod.net_input(d0, g)
    inp_b = mod.net_input(d0, g)
    check('延迟窗口内仍执行旧输入', inp_b['right'] is False and inp_b['left'] is True,
          'inp=%s' % inp_b)
    mod.CONFIG['net_input_delay'] = 2

    # 21. 快照桩位
    g2 = mod.Game()
    g2.state = 'fight'
    g2.mode = 'train'
    g2.net_mode = 'local'
    for _ in range(5):
        mod.update_fight(g2, 1 / 60)
    check('快照缓冲已记录', len(g2.snapshots) > 0, 'n=%s' % len(g2.snapshots))
    snap = g2.latest_snapshot()
    check('最新快照含双方状态', snap is not None and len(snap['f']) == 2, str(snap))

    # 22. 训练场无限能量 / 复位清连段
    g2.train_inf_energy = True
    g2.fighters[0].energy = 10.0
    mod.update_fight(g2, 1 / 60)
    check('训练场无限能量回满', abs(g2.fighters[0].energy - mod.ENERGY_MAX) < 0.1,
          'energy=%s' % round(g2.fighters[0].energy, 1))
    mod.reset_train_dummy(g2)
    check('训练复位清连段伤害', g2.fighters[1].hit_dmg == 0.0,
          'dmg=%s' % g2.fighters[1].hit_dmg)

    # 23. 帧表骨架
    p0 = mod.Fighter(0, 'rex')
    check('idle 帧表取帧', mod.pose_frame(p0, 'idle') in mod.ACTION_FRAMES['idle'])
    check('未知姿态回帧 0', mod.pose_frame(p0, 'ghost') == 0)


def stage_robustness(mod):
    print('\n==== [robustness] 健壮性/边界兜底 ====')
    # 1. 配置数值校验：非法/越界回退默认与下限
    check('配置守卫防御值下限 ≥1', mod.CONFIG['guard_gauge_max'] >= 1.0)
    check('配置重力已映射', abs(mod.CONFIG['gravity'] - 2400.0) < 1e-6)
    check('模块常量 GRAV 与配置对齐', abs(mod.GRAV - mod.CONFIG['gravity']) < 1e-6)
    check('模块常量 ENERGY_MAX 与配置对齐', abs(mod.ENERGY_MAX - mod.CONFIG['energy_max']) < 1e-6)
    check('非法数值回退默认', mod._num_coerce('energy_reg', 'bad', 5.0) == 5.0)
    check('下限钳制生效', mod._num_coerce('guard_gauge_max', 0, 100.0) >= 1.0)
    check('负速度配置不被钳成 0', mod.CONFIG['tech_launch_vy'] < 0 and mod.CONFIG['tech_stand_vy'] < 0)

    # 2. 安全时间戳
    now = 1700000000.0
    check('ts 非数值回退当前时刻', mod._safe_ts('abc', now) == now)
    check('ts None 回退当前时刻', mod._safe_ts(None, now) == now)
    check('ts 数值透传', abs(mod._safe_ts(now - 5.0, now) - (now - 5.0)) < 1e-9)

    # 3. reset_round 字段复位
    f = mod.Fighter(0, 'rex')
    f.anim = 0.8; f.pose = 'hit'; f.def_buff_t = 0.5
    f.ai_plan = 'super'; f.ai_act_done = False; f.ai_guard_t = 0.4
    f.net_mask = 7; f.net_prev = 3; f.net_delay_buf = [1, 2]; f.net_last_ping = 1.0
    f.reset_round()
    check('复位后姿态 idle', f.pose == 'idle')
    check('复位后无防御增益', f.def_buff_t == 0.0)
    check('复位后 AI 计划重置', f.ai_plan == 'approach' and f.ai_act_done is True)
    check('复位后远端输入缓冲清空', f.net_delay_buf == [] and f.net_mask == 0 and f.net_prev == 0)

    # 4. 缓冲超限断开：mock sock 持续返回无换行字节
    class _FatSock:
        def recv(self, n):
            return b'x' * (n * 4)
    res, buf = None, b''
    for _ in range(20):
        res = mod.recv_line(_FatSock(), buf)
        if res is None:
            break
        buf = res[1]
    check('缓冲超限判定断开', res is None)


# ---------------------------------------------------------------- 阶段三：stub 冒烟

def stage_smoke_stub(mod):
    print('\n==== [smoke] stub pygame 状态/动作/渲染冒烟 ====')
    g = mod.Game()
    print('  Game ok; state=', g.state, 'fighters=', [f.def_id for f in g.fighters])

    # 各状态 step 一次
    for st in ('menu', 'train_diff', 'select', 'fight', 'match_end',
               'room_host', 'room_client'):
        g.state = st
        try:
            mod.step(g, 0.016)
            check('step %s' % st, True)
        except Exception as e:
            check('step %s' % st, False, '%s: %s' % (type(e).__name__, e))

    # 战斗推进 30 帧
    g.state = 'fight'
    g.net_mode = 'local'
    g.fighters[1].ai = True
    try:
        for _ in range(30):
            mod.update_fight(g, 0.016)
        check('30 帧战斗推进', True)
    except Exception as e:
        check('30 帧战斗推进', False, '%s: %s' % (type(e).__name__, e))

    # 序列化往返
    try:
        sd = g.to_state_dict()
        f0 = mod.dummy_fighter(sd['f'][0])
        check('序列化往返', f0.def_id is not None)
    except Exception as e:
        check('序列化往返', False, '%s: %s' % (type(e).__name__, e))

    # 动作/命中/特效专项（普攻三段 / 技能 / 大招 / 格挡 / 倒地）
    g2 = mod.Game()
    a0, a1 = g2.fighters
    a0.x, a1.x = 300, 360
    try:
        for idx in range(3):
            a0.start_attack(idx)
            for _ in range(20):
                mod.update_fighter(a0, a1, g2, 0.016, idle_input())
                mod.update_fighter(a1, a0, g2, 0.016, idle_input())
        check('普攻三段动作推进', a1.hp <= 100)

        a0.energy = 80
        a1.x, a1.y = a0.x + 70, a0.y
        a0.start_skill(g2)
        for _ in range(20):
            mod.update_fighter(a0, a1, g2, 0.016, idle_input())
            mod.update_projs(g2, 0.016)
        check('技能/投射物推进', True)

        a0.energy = 80
        a1.x, a1.y = a0.x + 70, a0.y
        a0.start_super(g2)
        for _ in range(40):
            mod.update_fighter(a0, a1, g2, 0.016, idle_input())
            mod.update_projs(g2, 0.016)
            mod.update_fx(g2, 0.016)
        check('大招/特效推进', True)

        a1.state = 'guard'
        a1.hp = 100
        a0.start_attack(0)
        for _ in range(10):
            mod.update_fighter(a0, a1, g2, 0.016, dict(idle_input(), guard=True))
        check('格挡分支推进', True)

        a1.state = 'ko'
        a1.vy = -300
        a1.ko_t = 0
        for _ in range(40):
            mod.update_fighter(a1, a0, g2, 0.016, idle_input())
        check('KO 落地物理推进', a1.on_ground)
    except Exception as e:
        check('动作/特效专项', False, '%s: %s' % (type(e).__name__, e))

    # stub 渲染：各状态抓 Attribute/Key/Type 错误
    mod.R_SURF = _Stub()
    for st in ('menu', 'train_diff', 'select', 'fight', 'match_end',
               'room_host', 'room_client'):
        g2.state = st
        g2.title_t = 1.2
        g2.net_mode = 'local'
        if st == 'fight':
            g2.fighters[1].ai = True
            for _ in range(12):
                mod.update_fight(g2, 0.016)
        try:
            mod.render(mod.R_SURF, g2)
            check('render %s' % st, True)
        except Exception as e:
            check('render %s' % st, False, '%s: %s' % (type(e).__name__, e))

    for nm, mode in (('host', 'host'), ('client', 'client')):
        g2.net_mode = mode
        g2.state = 'select'
        try:
            mod.render(mod.R_SURF, g2)
            check('render select %s' % nm, True)
        except Exception as e:
            check('render select %s' % nm, False, '%s: %s' % (type(e).__name__, e))


# ---------------------------------------------------------------- 阶段四：真实 pygame 渲染

def _has_pygame():
    """检测真实安装的 pygame（不受 stub 注入 sys.modules 影响）。"""
    try:
        return importlib.util.find_spec('pygame') is not None
    except Exception:
        return False


def _import_real_pygame():
    """弹出 stub 后导入真实 pygame；不可用返回 None。"""
    sys.modules.pop('pygame', None)
    try:
        import pygame
        return pygame
    except Exception:
        return None


def stage_render_real():
    print('\n==== [render] 真实 pygame dummy 无头验收 ====')
    if not _has_pygame():
        skip('真实 pygame 渲染', '本机未安装 pygame，跳过（stub 阶段已覆盖逻辑路径）')
        return
    pygame = _import_real_pygame()
    if pygame is None:
        skip('真实 pygame 渲染', '真实 pygame 导入失败，跳过')
        return
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
    os.environ['SDL_AUDIODRIVER'] = 'dummy'
    mod = load_module_real()
    import pygame.surfarray  # 子模块需显式导入
    pygame.init()
    screen = pygame.display.set_mode((mod.W, mod.H))
    mod.R_SURF = pygame.Surface((mod.W, mod.H))
    g = mod.Game()

    def nonblack(surf):
        return int(pygame.surfarray.array3d(surf).sum())

    for st in ('menu', 'train_diff', 'select', 'fight', 'match_end',
               'room_host', 'room_client'):
        g.state = st
        g.title_t = 1.2
        g.net_mode = 'local'
        if st == 'fight':
            g.fighters[1].ai = True
            for _ in range(12):
                mod.update_fight(g, 0.016)
        try:
            mod.render(screen, g)
            check('render %s 非全黑' % st, nonblack(mod.R_SURF) > 0)
        except Exception as e:
            check('render %s 非全黑' % st, False, '%s: %s' % (type(e).__name__, e))

    g.state = 'fight'
    g.net_mode = 'local'
    try:
        for _ in range(60):
            mod.update_fight(g, 0.016)
            mod.render(screen, g)
        check('60 帧真实物理+渲染', True)
    except Exception as e:
        check('60 帧真实物理+渲染', False, '%s: %s' % (type(e).__name__, e))
    pygame.quit()


def load_module_real():
    """真实 pygame 环境下加载源码（不经 stub）。"""
    for name in list(sys.modules):
        if name == 'pygame' or name.startswith('pygame.'):
            sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location('street_duel', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- 阶段五：平衡基准报告

def stage_balance():
    print('\n==== [balance] 导出平衡基准报告 ====')
    mod = load_module()
    cfg = mod.CONFIG
    lines = []
    lines.append('# 平衡数据回归基准报告（B4）')
    lines.append('')
    lines.append('> 由 `_src/run_checks.py --balance` 从源码数据表自动导出，用于后续调平衡时对照回归。')
    lines.append('> 帧数按 60fps 折算；`on_block` 为被防后攻防差值（帧，负值表示可被惩罚）；`on_hit` 为命中后帧差。')
    lines.append('')

    lines.append('## 全局参数')
    lines.append('')
    lines.append('| 参数 | 值 |')
    lines.append('| --- | --- |')
    for k, v in cfg.items():
        lines.append('| `%s` | %s |' % (k, v))
    lines.append('')
    lines.append('- 血量统一：100；能量上限：%s；技能耗能量见各表；必杀满能量释放（%s）。'
                 % (mod.ENERGY_MAX, mod.ENERGY_MAX))
    lines.append('- 防御：单次格挡耗防御值 %s，站立每秒回复 %s，破防硬直 %ss；'
                 % (cfg['guard_hit_cost'], cfg['guard_block_recover'],
                    cfg['guard_break_stun']))
    lines.append('  完美格挡窗口 %ss、剩余伤害比例 %s、攻击者硬直 %ss；投技伤害 %s、硬直 %ss。'
                 % (cfg['perfect_guard_window'], cfg['perfect_guard_dmg'],
                    cfg['perfect_guard_stun'], cfg['throw_dmg'],
                    cfg['throw_stun']))
    lines.append('')

    lines.append('## 角色总览')
    lines.append('')
    lines.append('| 编号 | 角色 | 定位 | 速度 | 跳跃 | 普攻三段伤害 | 三段合计 | 技能伤害 | 必杀伤害 |')
    lines.append('| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
    totals = {'atk': [], 'skill': [], 'super': []}
    for i, rid in enumerate(mod.ORDER):
        d = mod.FIGHTERS[rid]
        atk = [a['dmg'] for a in d['attacks']]
        atk_sum = sum(atk)
        sk = d['skill'].get('dmg', 0)
        sk_kind = d['skill'].get('kind', '')
        sk_label = '护甲' if sk_kind == 'armor' else sk
        sp = d['super']['dmg']
        totals['atk'].append(atk_sum)
        if sk_kind != 'armor':
            totals['skill'].append(sk)
        totals['super'].append(sp)
        lines.append('| %d | %s（%s） | %s | %s | %s | %s | %s | %s | %s |'
                     % (i + 1, d['name'], rid, d['sub'], d['speed'],
                        round(abs(d['jump']), 2), '/'.join(str(x) for x in atk),
                        atk_sum, sk_label, sp))
    lines.append('')

    def spread(key):
        vals = totals[key]
        return min(vals), max(vals), max(vals) - min(vals)

    lines.append('### 伤害离散度（越低越接近同一基准）')
    lines.append('')
    lines.append('| 维度 | 最低 | 最高 | 极差 |')
    lines.append('| --- | --- | --- | --- |')
    for label, key in (('普攻三段合计', 'atk'), ('技能伤害', 'skill'), ('必杀伤害', 'super')):
        lo, hi, rng = spread(key)
        lines.append('| %s | %s | %s | %s |' % (label, lo, hi, rng))
    lines.append('')

    lines.append('## 逐角色帧数据')
    lines.append('')
    for rid in mod.ORDER:
        d = mod.FIGHTERS[rid]
        lines.append('### %s（%s / %s）' % (d['name'], rid, d['sub']))
        lines.append('')
        lines.append('| 招式 | 伤害 | 击退 | 硬直(s) | 前摇 | 生效 | 收招 | on_block(帧) | on_hit(帧) | 段位 |')
        lines.append('| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |')
        for j, a in enumerate(d['attacks']):
            lines.append('| 普攻%d | %s | %s | %s | %s | %s | %s | %s | %s | %s |'
                         % (j + 1, a['dmg'], a['kb'], round(a['stun'], 2),
                            round(a['startup'], 2), round(a['active'], 2),
                            round(a['recovery'], 2), a['on_block'], a['on_hit'],
                            a['hitzone']))
        sk = d['skill']
        sk_dmg = sk.get('dmg', 0)
        sk_dmg_label = '护甲（减伤50%/4s）' if sk.get('kind') == 'armor' else sk_dmg
        lines.append('| 技能 %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |'
                     % (mod.SKILL_NAMES.get(rid, ''), sk_dmg_label, sk['kb'],
                        round(sk['stun'], 2), round(sk['startup'], 2),
                        round(sk['active'], 2), round(sk['recovery'], 2),
                        sk['on_block'], sk['on_hit'], sk['hitzone']))
        sp = d['super']
        lines.append('| 必杀 %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |'
                     % (mod.SUPER_NAMES.get(rid, ''), sp['dmg'], sp['kb'],
                        round(sp['stun'], 2), round(sp['startup'], 2),
                        round(sp['active'], 2), round(sp['recovery'], 2),
                        sp['on_block'], sp['on_hit'], sp['hitzone']))
        lines.append('')

    lines.append('## AI 难度倾向')
    lines.append('')
    lines.append('| 难度 | 反应帧区间 | 必杀倾向 | 技能倾向 | 进攻倾向 | 防守倾向 | 跳跃倾向 |')
    lines.append('| --- | --- | --- | --- | --- | --- | --- |')
    for lv in mod.AI_LEVELS:
        lines.append('| %s | %s | %s | %s | %s | %s | %s |'
                     % (lv['name'], lv['re'], lv['super'], lv['skill'],
                        lv['atk'], lv['guard'], lv['jump']))
    lines.append('')

    with open(BALANCE_MD, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines))
    check('平衡基准报告已写入', True, BALANCE_MD)
    print('  BALANCE REPORT WRITTEN: %s' % BALANCE_MD)
    print('  characters=%d atk_sum range=%s skill range=%s super range=%s'
          % (len(mod.ORDER), spread('atk'), spread('skill'), spread('super')))


# ---------------------------------------------------------------- 阶段六：截图导出

def stage_shots():
    print('\n==== [shots] 导出状态帧 PNG ====')
    if not _has_pygame():
        skip('状态帧截图', '本机未安装 pygame，跳过')
        return
    pygame = _import_real_pygame()
    if pygame is None:
        skip('状态帧截图', '真实 pygame 导入失败，跳过')
        return
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
    os.environ['SDL_AUDIODRIVER'] = 'dummy'
    mod = load_module_real()
    os.makedirs(SHOTS_DIR, exist_ok=True)
    pygame.init()
    screen = pygame.display.set_mode((mod.W, mod.H))
    mod.R_SURF = pygame.Surface((mod.W, mod.H))
    g = mod.Game()

    def shoot(name):
        mod.render(screen, g)
        pygame.image.save(mod.R_SURF, os.path.join(SHOTS_DIR, name + '.png'))
        print('  saved', name)

    g.state = 'menu'; g.title_t = 1.2; shoot('01_menu')
    g.state = 'train_diff'; shoot('02_diff')
    g.state = 'select'; mod.mouse_pos = (300, 150); shoot('03_select')
    g.state = 'fight'; g.fighters[1].ai = True
    for _ in range(20):
        mod.update_fight(g, 0.016)
    shoot('04_fight')
    g.state = 'match_end'; g.wins = [2, 0]; shoot('05_match_end')
    g.state = 'room_host'; shoot('06_host')
    g.state = 'room_client'; shoot('07_client')
    pygame.quit()
    check('状态帧截图导出', True, SHOTS_DIR)


# ---------------------------------------------------------------- 入口

def main():
    ap = argparse.ArgumentParser(description='街头对决 综合自检/回归/冒烟入口')
    ap.add_argument('--preflight', action='store_true')
    ap.add_argument('--regression', action='store_true')
    ap.add_argument('--smoke', action='store_true')
    ap.add_argument('--render', action='store_true')
    ap.add_argument('--balance', action='store_true')
    ap.add_argument('--shots', action='store_true')
    ap.add_argument('--all', action='store_true')
    args = ap.parse_args()

    if not (args.preflight or args.regression or args.smoke or args.render
            or args.balance or args.shots):
        args.preflight = args.regression = args.smoke = True
    if args.all:
        args.preflight = args.regression = args.smoke = args.render = True
        args.balance = args.shots = True

    mod = None
    if args.preflight:
        mod = stage_preflight()
    if args.regression:
        if mod is None:
            mod = load_module()
        stage_regression(mod)
        stage_robustness(mod)
    if args.smoke:
        if mod is None:
            mod = load_module()
        stage_smoke_stub(mod)
    if args.render:
        stage_render_real()
    if args.balance:
        stage_balance()
    if args.shots:
        stage_shots()

    print('\n==== 汇总：%d 通过, %d 失败, %d 跳过 ===='
          % (len(PASS), len(FAIL), len(SKIP)))
    if FAIL:
        for line in FAIL:
            print('  - ' + line)
        sys.exit(1)
    print('ALL CHECKS PASS')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
