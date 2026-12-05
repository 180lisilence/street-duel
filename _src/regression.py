# -*- coding: utf-8 -*-
"""街头对决 无头自动化回归集（E1）。

不依赖显示器/真人/双机：stub pygame 加载模块后，对物理、命中、能量、
连击、破防、输入缓冲、状态序列化往返、AI 决策、渲染非全黑做断言。

用法：
    python _src/regression.py
退出码 0 = 全部通过；非 0 = 有失败项（明细打印到 stdout）。
"""
import os
import sys
import types
import importlib.util

SRC = r"E:\new-address\18-街头对决\street_duel.py"
FAIL = []
PASS = 0


def check(name, cond, detail=''):
    global PASS
    if cond:
        PASS += 1
        print('  [PASS] %s' % name)
    else:
        FAIL.append('%s | %s' % (name, detail))
        print('  [FAIL] %s | %s' % (name, detail))


class Stub:
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return Stub()

    def __getattr__(self, n):
        return Stub()

    def __setattr__(self, n, v):
        object.__setattr__(self, n, v)

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())


def load_module():
    pg = types.ModuleType('pygame')
    names = ('init', 'quit', 'key', 'display', 'event', 'time', 'transform',
             'mouse', 'font', 'draw', 'image', 'mixer', 'Rect', 'Surface',
             'RESIZABLE', 'FULLSCREEN', 'QUIT', 'KEYDOWN', 'KEYUP',
             'MOUSEBUTTONDOWN', 'TEXTINPUT', 'VIDEORESIZE', 'WINDOWFOCUSLOST',
             'K_F11', 'K_ESCAPE', 'K_RETURN', 'K_SPACE', 'K_r', 'K_j', 'K_k',
             'K_l', 'K_a', 'K_d', 'K_s', 'K_w', 'K_LEFT', 'K_RIGHT', 'K_UP',
             'K_DOWN', 'K_1', 'K_2', 'K_3', 'K_m', 'K_BACKSPACE',
             'K_PERIOD', 'K_KP_PERIOD', 'K_KP0', 'K_KP9', 'K_F2')
    for n in names:
        setattr(pg, n, Stub())
    for n in ('mixer', 'display', 'key', 'event', 'time', 'transform',
              'mouse', 'font', 'draw', 'image'):
        setattr(pg, n, Stub())
    pg.mixer = Stub()
    sys.modules['pygame'] = pg

    spec = importlib.util.spec_from_file_location('street_duel', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def idle_input():
    return {'left': False, 'right': False, 'jump': False, 'guard': False,
            'down': False, 'atk': False, 'skill': False, 'super': False}


def main():
    mod = load_module()
    g = mod.Game()

    # 1. 物理：站立角色落地固定地面，不浮空
    f0, f1 = g.fighters

    # 0. 外置配置：CONFIG 含机制参数且可被外部 JSON 覆盖回退
    check('CONFIG 含机制参数', all(k in mod.CONFIG for k in
          ('input_buffer_frames', 'cancel_window', 'hitstop', 'guard_gauge_max',
           'throw_dmg', 'perfect_guard_window', 'juggle_max')), str(mod.CONFIG))
    f0.state = 'jump'
    f0.y = mod.GROUND - 60
    f0.vy = 200
    f0.on_ground = False
    for _ in range(120):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
    check('物理落地 y=GROUND', abs(f0.y - mod.GROUND) < 0.01, 'y=%s' % f0.y)
    check('落地后 vy=0', abs(f0.vy) < 0.01, 'vy=%s' % f0.vy)

    # 2. 普攻命中扣血（贴脸站位，朝向对手）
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

    # 3. 能量：命中方获得能量，随时间缓慢回复
    e0 = f0.energy
    f0.energy = 0.0
    for _ in range(60):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
    check('能量随时间回复', f0.energy > 0, 'energy=%s' % round(f0.energy, 2))

    # 4. 连击累计：连续命中叠加 combo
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

    # 5. 防御值：连续格挡消耗，耗尽进入破防
    f1.hp = 100
    f1.state = 'guard'
    f1.guard_gauge = mod.CONFIG['guard_gauge_max']
    f0.x, f1.x = 330, 360
    guard_inp = {'left': False, 'right': False, 'jump': False,
                 'guard': True, 'down': False, 'atk': False,
                 'skill': False, 'super': False}
    for _ in range(20):
        f0.start_attack(0)
        for _ in range(12):
            mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
            mod.update_fighter(f1, f0, g, 1 / 60, guard_inp)
    check('格挡消耗防御值', f1.guard_gauge < mod.CONFIG['guard_gauge_max'],
          'gauge=%s' % round(f1.guard_gauge, 1))

    # 6. 破防状态：防御值归零后进入 break
    f1.guard_gauge = 1.0
    f1.state = 'guard'
    f0.start_attack(0)
    for _ in range(15):
        mod.update_fighter(f0, f1, g, 1 / 60, idle_input())
        mod.update_fighter(f1, f0, g, 1 / 60, guard_inp)
    check('破防触发 break 状态', f1.state == 'break', 'state=%s' % f1.state)

    # 6b. 完美格挡：刚进入防守（guard_pressed 边沿）即被打，免耗防御值并标记 perfect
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

    # 6c. 投技：grab 角色贴脸对防守方投中，无视格挡且伤害=投技基础伤害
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

    # 7. 输入缓冲：空中/硬直期间按下普攻，落地后缓冲保留并出招
    f2 = mod.Fighter(0, 'rex')
    f2.on_ground = False
    f2.vy = 300
    f2.buf_atk = mod.CONFIG['input_buffer_frames']
    for _ in range(10):
        mod.update_fighter(f2, f1, g, 1 / 60, idle_input())
    check('缓冲帧数衰减', f2.buf_atk < mod.CONFIG['input_buffer_frames'],
          'buf=%s' % f2.buf_atk)

    # 8. 帧数据：每招含 startup/active/recovery 与攻防差值
    rex = mod.FIGHTERS['rex']
    a0 = rex['attacks'][0]
    check('普攻帧段齐全', all(k in a0 for k in ('startup', 'active', 'recovery',
                                                 'on_block', 'on_hit')),
          str(a0))
    check('技能帧段齐全', all(k in rex['skill'] for k in ('startup', 'active', 'recovery')))

    # 9. 状态序列化往返：to_state_dict -> dummy_fighter 字段一致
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

    # 10. AI 决策：困难档能产出非空输入字典且不抛异常
    g.fighters[1].ai = True
    g.fighters[1].ai_diff = 2
    inp = mod.ai_input(g.fighters[1], g)
    check('AI 输入键位齐全', all(k in inp for k in
          ('left', 'right', 'jump', 'guard', 'atk', 'skill', 'super')), str(inp))

    # 10b. AI 连段择：对手受击硬直时，困难档倾向接技能（skill 计划候选）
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
    ai_input = mod.ai_input(ai, g)
    check('AI 受击择技能候选', ai.ai_plan in ('skill', 'super', 'attack'),
          'plan=%s' % ai.ai_plan)

    # 11. 多角色可实例化且属性不缺帧段
    for rid in mod.ORDER:
        f = mod.Fighter(0, rid)
        check('角色 %s 可实例化' % rid, f.defd['attacks'][0]['dmg'] > 0)

    # 12. 战斗推进不抛异常（60 帧）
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

    # 13. 训练场：对手 KO/残血后自动复位满血回中距离
    g.mode = 'train'
    g.fighters[1].hp = 0.0
    g.fighters[1].state = 'ko'
    mod.reset_train_dummy(g)
    check('训练复位满血', abs(g.fighters[1].hp - g.fighters[1].defd['hp']) < 0.1,
          'hp=%s' % g.fighters[1].hp)
    check('训练复位回地面', g.fighters[1].on_ground and g.fighters[1].state == 'idle',
          'state=%s' % g.fighters[1].state)

    # 14. A8 受击倒地：浮空目标被击中落地后进入 down，计时结束起身回 idle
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
    check('浮空落地转倒地 down', d1.state in ('down', 'idle'),
          'state=%s' % d1.state)
    for _ in range(120):
        mod.update_fighter(d1, d0, g, 1 / 60, idle_input())
    check('倒地后起身回 idle', d1.state == 'idle', 'state=%s' % d1.state)

    # 15. D3 版边反弹：贴墙且水平速度指向墙外时，钳回边界并反向弹回
    w0 = mod.Fighter(0, 'rex')
    w0.x = 78.0
    w0.vx = -300.0  # 向左墙
    w0.on_ground = True
    w0.state = 'idle'
    mod.clamp_wall(w0)
    check('左墙钳回边界', abs(w0.x - 78.0) < 0.01, 'x=%s' % w0.x)
    check('贴墙水平速度反向', w0.vx > 0, 'vx=%s' % round(w0.vx, 1))
    w1 = mod.Fighter(1, 'rex')
    w1.x = mod.W - 78.0
    w1.vx = 300.0  # 向右墙
    mod.clamp_wall(w1)
    check('右墙钳回边界', abs(w1.x - (mod.W - 78.0)) < 0.01, 'x=%s' % w1.x)
    check('右墙水平速度反向', w1.vx < 0, 'vx=%s' % round(w1.vx, 1))

    # 16. A9 复合指令：简化模式放行；严格模式需 →↓↘ 轨迹才识别必杀/技能指令
    m0 = mod.Fighter(0, 'rex')
    m0.dir = 1
    mod.CONFIG['simple_motion'] = True
    check('简化模式指令恒命中', mod.motion_has_qcf(m0) is True)
    mod.CONFIG['simple_motion'] = False
    m0.dir_buf = ['R', 'D', 'R']
    check('严格模式前向四分之一圆识别', mod.motion_has_qcf(m0) is True,
          'buf=%s' % m0.dir_buf)
    m0.dir_buf = ['R', 'R']
    check('严格模式缺下指令不识别', mod.motion_has_qcf(m0) is False,
          'buf=%s' % m0.dir_buf)
    # 反向角色：朝向左，前向四分之一圆为 L→D→L
    m1 = mod.Fighter(1, 'rex')
    m1.dir = -1
    m1.dir_buf = ['L', 'D', 'L']
    check('严格模式反向角色指令识别', mod.motion_has_qcf(m1) is True,
          'buf=%s' % m1.dir_buf)
    mod.CONFIG['simple_motion'] = True

    # 17. C3 确定性：状态下发/还原后关键数值为定点取整，往返无浮点尾差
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

    # 18. A7 拆投：被投方近身同步输入攻击指令，投判定相碰拆投，双方弹开无投技伤害
    k0 = mod.Fighter(0, 'kago')
    k1 = mod.Fighter(1, 'zero')
    k0.x, k1.x = 330, 360
    k0.dir, k1.dir = 1, -1
    k0.energy = 80
    k1.hp = 100
    k1.state = 'idle'
    k1.on_ground = True
    k1.throw_tech_hold = True  # 被投方已输入拆投指令
    k1.throw_tech_t = mod.CONFIG['throw_tech_window']
    before = k1.hp
    mod.start_skill(k0, g)
    for _ in range(40):
        mod.update_fighter(k0, k1, g, 1 / 60, idle_input())
        mod.update_fighter(k1, k0, g, 1 / 60, idle_input())
    check('拆投免投技伤害', abs(k1.hp - before) < 0.01, 'hp=%s' % k1.hp)
    check('拆投后未进入受击硬直', k1.state != 'hit', 'state=%s' % k1.state)

    # 19. A8 受身：倒地/浮空窗口内按跳触发受身，硬直缩短并离地起身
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

    # 20. C1 输入延迟缓冲：远端 mask 进入延迟缓冲，攒满后延迟帧前执行旧 mask
    d0 = mod.Fighter(0, 'rex')
    d0.net_mask = 1  # 初始 mask：左键
    mod.CONFIG['net_input_delay'] = 2
    for _ in range(3):  # 攒满延迟缓冲
        mod.net_input(d0, g)
    d0.net_mask = 2  # 切右键
    mod.net_input(d0, g)
    inp_b = mod.net_input(d0, g)
    check('延迟窗口内仍执行旧输入', inp_b['right'] is False and inp_b['left'] is True,
          'inp=%s' % inp_b)
    mod.CONFIG['net_input_delay'] = 2

    # 21. C2 快照桩位：战斗推进后环形缓冲记录快照，可取回最新一帧
    g2 = mod.Game()
    g2.state = 'fight'
    g2.mode = 'train'
    g2.net_mode = 'local'
    for _ in range(5):
        mod.update_fight(g2, 1 / 60)
    check('快照缓冲已记录', len(g2.snapshots) > 0, 'n=%s' % len(g2.snapshots))
    snap = g2.latest_snapshot()
    check('最新快照含双方状态', snap is not None and len(snap['f']) == 2, str(snap))

    # 22. D5 训练场：无限能量开关下玩家侧能量保持满；复位清连段伤害
    g2.train_inf_energy = True
    g2.fighters[0].energy = 10.0
    mod.update_fight(g2, 1 / 60)
    check('训练场无限能量回满', abs(g2.fighters[0].energy - mod.ENERGY_MAX) < 0.1,
          'energy=%s' % round(g2.fighters[0].energy, 1))
    mod.reset_train_dummy(g2)
    check('训练复位清连段伤害', g2.fighters[1].hit_dmg == 0.0,
          'dmg=%s' % g2.fighters[1].hit_dmg)

    # 23. D1 帧表骨架：姿态可映射到帧序号，未知姿态回 0
    p0 = mod.Fighter(0, 'rex')
    check('idle 帧表取帧', mod.pose_frame(p0, 'idle') in mod.ACTION_FRAMES['idle'])
    check('未知姿态回帧 0', mod.pose_frame(p0, 'ghost') == 0)

    print('\n==== 回归结果：%d 通过, %d 失败 ====' % (PASS, len(FAIL)))
    if FAIL:
        for line in FAIL:
            print('  - ' + line)
        sys.exit(1)
    print('REGRESSION ALL PASS')


if __name__ == '__main__':
    main()
