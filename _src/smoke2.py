# -*- coding: utf-8 -*-
"""动作/命中/特效专项冒烟。"""
import sys, types, importlib.util

SRC = r"E:\new-address\18-街头对决\street_duel.py"


class Stub:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return Stub()
    def __getattr__(self, n): return Stub()
    def __setattr__(self, n, v): object.__setattr__(self, n, v)
    def __bool__(self): return False
    def __iter__(self): return iter(())


pg = types.ModuleType("pygame")
for n in ("init", "quit", "key", "display", "event", "time", "transform",
          "mouse", "font", "draw", "image", "mixer", "Rect", "Surface",
          "RESIZABLE", "FULLSCREEN", "QUIT", "KEYDOWN", "KEYUP", "MOUSEBUTTONDOWN",
          "TEXTINPUT", "VIDEORESIZE", "WINDOWFOCUSLOST", "K_F11", "K_ESCAPE",
          "K_RETURN", "K_SPACE", "K_r", "K_j", "K_k", "K_l", "K_a", "K_d", "K_s",
          "K_w", "K_LEFT", "K_RIGHT", "K_UP", "K_DOWN", "K_1", "K_2", "K_3",
          "K_BACKSPACE", "K_PERIOD", "K_KP_PERIOD", "K_KP0", "K_KP9", "K_F2"):
    setattr(pg, n, Stub())
for n in ("mixer", "display", "key", "event", "time", "transform", "mouse",
          "font", "draw", "image"):
    setattr(pg, n, Stub())
pg.mixer = Stub()
sys.modules["pygame"] = pg

spec = importlib.util.spec_from_file_location("street_duel", SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

g = mod.Game()
f0, f1 = g.fighters
f0.x, f1.x = 300, 360

# 普攻三段
for idx in range(3):
    f0.start_attack(idx)
    print("attack", idx, "state", f0.state, "act", f0.act["kind"])
    for _ in range(20):
        mod.update_fighter(f0, f1, g, 0.016, {"left": False, "right": False,
            "jump": False, "guard": False, "atk": False, "skill": False, "super": False})
    print("  after frames hp1=", round(f1.hp, 1), "state1=", f1.state)

# 技能（给满能量）
f0.energy = 80
f1.x, f1.y = f0.x + 70, f0.y
f0.start_skill(g)
print("skill state", f0.state, "kind", f0.act["def"]["kind"], "projs", len(g.projs))
for _ in range(20):
    mod.update_fighter(f0, f1, g, 0.016, {"left": False, "right": False,
        "jump": False, "guard": False, "atk": False, "skill": False, "super": False})
    mod.update_projs(g, 0.016)
print("  hp1=", round(f1.hp, 1), "projs", len(g.projs))

# 大招
f0.energy = 80
f1.x, f1.y = f0.x + 70, f0.y
f0.start_super(g)
print("super state", f0.state, "kind", f0.act["def"]["kind"])
for _ in range(40):
    mod.update_fighter(f0, f1, g, 0.016, {"left": False, "right": False,
        "jump": False, "guard": False, "atk": False, "skill": False, "super": False})
    mod.update_projs(g, 0.016)
    mod.update_fx(g, 0.016)
print("  hp1=", round(f1.hp, 1), "state1=", f1.state)

# 格挡
f1.state = "guard"
f1.hp = 100
f0.start_attack(0)
for _ in range(10):
    mod.update_fighter(f0, f1, g, 0.016, {"left": False, "right": False,
        "jump": False, "guard": True, "atk": False, "skill": False, "super": False})
print("guard hp1=", round(f1.hp, 1))

# 多帧物理/落地
f1.state = "ko"
f1.vy = -300
f1.ko_t = 0
for _ in range(40):
    mod.update_fighter(f1, f0, g, 0.016, {"left": False, "right": False,
        "jump": False, "guard": False, "atk": False, "skill": False, "super": False})
print("ko landed y=", round(f1.y, 1), "on_g=", f1.on_ground)

print("SMOKE2 DONE")
