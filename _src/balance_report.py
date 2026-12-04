# -*- coding: utf-8 -*-
"""B4 平衡数据回归基准报告生成器。

无头读取 street_duel.py 的角色数据表，导出全角色血量/速度/跳跃、
普攻三段伤害与帧段、技能/必杀伤害、能量消耗、攻防差值等对比基准，
写入 _src/balance_baseline.md，供后续调平衡时对照回归。

用法：
    python _src/balance_report.py
退出码 0 = 报告生成成功；非 0 = 加载/导出异常。
"""
import os
import sys
import types
import importlib.util

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'street_duel.py')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   'balance_baseline.md')


def load_module():
    pg = types.ModuleType('pygame')
    names = ('init', 'quit', 'key', 'display', 'event', 'time', 'transform',
             'mouse', 'font', 'draw', 'image', 'mixer', 'Rect', 'Surface',
             'RESIZABLE', 'FULLSCREEN', 'QUIT', 'KEYDOWN', 'KEYUP',
             'MOUSEBUTTONDOWN', 'TEXTINPUT', 'VIDEORESIZE', 'WINDOWFOCUSLOST')
    for n in names:
        setattr(pg, n, Stub())
    pg.mixer = Stub()
    sys.modules['pygame'] = pg
    spec = importlib.util.spec_from_file_location('street_duel', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def f3(v):
    return round(v, 2)


def main():
    mod = load_module()
    cfg = mod.CONFIG
    lines = []
    lines.append('# 平衡数据回归基准报告（B4）')
    lines.append('')
    lines.append('> 由 `_src/balance_report.py` 从源码数据表自动导出，用于后续调平衡时对照回归。')
    lines.append('> 帧数按 60fps 折算；`on_block` 为被防后攻防差值（帧，负值表示可被惩罚）；`on_hit` 为命中后帧差。')
    lines.append('')

    # 全局参数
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

    # 角色总览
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
                        f3(abs(d['jump'])), '/'.join(str(x) for x in atk),
                        atk_sum, sk_label, sp))
    lines.append('')

    # 离散度（最高/最低/极差）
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

    # 逐角色帧数据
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
                         % (j + 1, a['dmg'], a['kb'], f3(a['stun']),
                            f3(a['startup']), f3(a['active']), f3(a['recovery']),
                            a['on_block'], a['on_hit'], a['hitzone']))
        sk = d['skill']
        sk_dmg = sk.get('dmg', 0)
        sk_dmg_label = '护甲（减伤50%/4s）' if sk.get('kind') == 'armor' else sk_dmg
        lines.append('| 技能 %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |'
                     % (mod.SKILL_NAMES.get(rid, ''), sk_dmg_label, sk['kb'],
                        f3(sk['stun']), f3(sk['startup']), f3(sk['active']),
                        f3(sk['recovery']), sk['on_block'], sk['on_hit'],
                        sk['hitzone']))
        sp = d['super']
        lines.append('| 必杀 %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |'
                     % (mod.SUPER_NAMES.get(rid, ''), sp['dmg'], sp['kb'],
                        f3(sp['stun']), f3(sp['startup']), f3(sp['active']),
                        f3(sp['recovery']), sp['on_block'], sp['on_hit'],
                        sp['hitzone']))
        lines.append('')

    # AI 难度档
    lines.append('## AI 难度倾向')
    lines.append('')
    lines.append('| 难度 | 反应帧区间 | 必杀倾向 | 技能倾向 | 进攻倾向 | 防守倾向 | 跳跃倾向 |')
    lines.append('| --- | --- | --- | --- | --- | --- | --- |')
    for lv in mod.AI_LEVELS:
        lines.append('| %s | %s | %s | %s | %s | %s | %s |'
                     % (lv['name'], lv['re'], lv['super'], lv['skill'],
                        lv['atk'], lv['guard'], lv['jump']))
    lines.append('')

    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines))
    print('BALANCE REPORT WRITTEN: %s' % OUT)
    print('characters=%d atk_sum range=%s skill range=%s super range=%s'
          % (len(mod.ORDER), spread('atk'), spread('skill'), spread('super')))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('BALANCE REPORT FAIL: %s: %s' % (type(e).__name__, e))
        sys.exit(1)
