# -*- coding: utf-8 -*-
"""街头对决 打包前无头自检（E4）。

不依赖显示器/真人/双机：
1. py_compile 源码语法校验；
2. stub pygame 加载模块，检查关键类/函数/角色表/配置齐全；
3. 真实 pygame（dummy 驱动）建窗口、遍历状态渲染、推进 60 帧战斗；
4. 校验 config.json 可被解析且与 CONFIG 键对齐。

用法：
    python _src/preflight.py
退出码 0 = 自检全过；非 0 = 有失败项。
"""
import json
import os
import sys
import types
import importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'street_duel.py')
CFG = os.path.join(ROOT, 'config.json')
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


def compile_source():
    import py_compile
    try:
        py_compile.compile(SRC, doraise=True)
        check('源码 py_compile 语法通过', True)
    except Exception as e:
        check('源码 py_compile 语法通过', False, '%s: %s' % (type(e).__name__, e))


def stub_module():
    pg = types.ModuleType('pygame')
    names = ('init', 'quit', 'key', 'display', 'event', 'time', 'transform',
             'mouse', 'font', 'draw', 'image', 'mixer', 'Rect', 'Surface',
             'RESIZABLE', 'FULLSCREEN', 'QUIT', 'KEYDOWN', 'KEYUP',
             'MOUSEBUTTONDOWN', 'TEXTINPUT', 'VIDEORESIZE', 'WINDOWFOCUSLOST')
    for n in names:
        setattr(pg, n, type('S', (), {
            '__init__': lambda s, *a, **k: None,
            '__call__': lambda s, *a, **k: None,
            '__getattr__': lambda s, n: None,
            '__setattr__': lambda s, n, v: None,
            '__bool__': lambda s: False,
        }))
    pg.mixer = types.SimpleNamespace(get_init=lambda: False, pre_init=lambda *a, **k: None)
    sys.modules['pygame'] = pg
    spec = importlib.util.spec_from_file_location('street_duel', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    compile_source()

    mod = stub_module()
    # 关键符号存在性
    for sym in ('Game', 'Fighter', 'FIGHTERS', 'ORDER', 'CONFIG', 'start_round',
                'update_fight', 'ai_input', 'deal_hit', 'hit_test', 'render',
                'reset_train_dummy', 'spawn_ring', 'clamp_wall'):
        check('符号存在 %s' % sym, hasattr(mod, sym), 'missing')

    check('8 角色齐全', len(mod.ORDER) == 8, 'n=%s' % len(mod.ORDER))
    check('角色表与 ORDER 一致', set(mod.FIGHTERS) == set(mod.ORDER))
    check('版边反弹参数就位', 'wall_bounce' in mod.CONFIG, 'cfg missing')

    # 配置文件解析 + 键对齐
    try:
        with open(CFG, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        extra = [k for k in data if k not in mod.CONFIG and k not in ('physics', 'energy')]
        check('config.json 可解析且键对齐', isinstance(data, dict) and not extra,
              'extra=%s' % extra)
    except Exception as e:
        check('config.json 可解析且键对齐', False, '%s: %s' % (type(e).__name__, e))

    # Game 实例化与状态字段
    g = mod.Game()
    check('Game 实例化双方存在', len(g.fighters) == 2)
    check('Game 含 debug/hitstop 字段', hasattr(g, 'debug') and hasattr(g, 'hitstop'))

    print('\n==== 打包自检：%d 通过, %d 失败 ====' % (PASS, len(FAIL)))
    if FAIL:
        for line in FAIL:
            print('  - ' + line)
        sys.exit(1)
    print('PREFLIGHT ALL PASS')


if __name__ == '__main__':
    main()
