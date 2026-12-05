# -*- coding: utf-8 -*-
"""无头静态冒烟：stub pygame，导入 street_duel，遍历各状态 step 一次，抓属性/键错误。"""
import sys, types, os, importlib.util

SRC = r"E:\new-address\18-街头对决\street_duel.py"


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
print("Game ok; state=", g.state, "fighters=", [f.def_id for f in g.fighters])

# 强制进入各状态并 step 一次（dt=0.016），不触发真实网络
for st in ("menu", "train_diff", "select", "fight", "match_end", "room_host", "room_client"):
    g.state = st
    try:
        mod.step(g, 0.016)
        print("step", st, "OK")
    except Exception as e:
        print("step", st, "FAIL:", type(e).__name__, e)

# 战斗推进若干帧
g.state = "fight"
g.net_mode = "local"
g.fighters[1].ai = True
for i in range(30):
    mod.update_fight(g, 0.016)
print("30 fight frames OK; hp=", [round(f.hp, 1) for f in g.fighters])

# 状态序列化往返
sd = g.to_state_dict()
f0 = mod.dummy_fighter(sd["f"][0])
print("serialize roundtrip OK; def=", f0.def_id)

print("SMOKE DONE")
