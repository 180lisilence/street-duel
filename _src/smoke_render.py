# -*- coding: utf-8 -*-
"""无头渲染冒烟：stub pygame，遍历各 state 调用 render，抓 Attribute/Key/Type 错误。"""
import sys, types, importlib.util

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

    def _n(self, o):
        return 0.0 if isinstance(o, Stub) else o

    def __mul__(self, o):
        return 0.0
    __rmul__ = __mul__
    def __add__(self, o):
        return self._n(o)
    __radd__ = __add__
    def __sub__(self, o):
        return 0.0
    __rsub__ = __sub__
    def __truediv__(self, o):
        return 1.0
    def __rtruediv__(self, o):
        return 1.0
    def __neg__(self):
        return 0.0
    def __abs__(self):
        return 0.0
    def __getitem__(self, k):
        return Stub()
    def __len__(self):
        return 0


pg = types.ModuleType("pygame")
for n in ("init", "quit", "key", "display", "event", "time", "transform",
          "mouse", "font", "draw", "image", "mixer", "Rect", "Surface",
          "RESIZABLE", "FULLSCREEN", "QUIT", "KEYDOWN", "KEYUP", "MOUSEBUTTONDOWN",
          "TEXTINPUT", "VIDEORESIZE", "WINDOWFOCUSLOST", "SRCALPHA",
          "K_F11", "K_ESCAPE",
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
mod.R_SURF = Stub()

states = ["menu", "train_diff", "select", "fight", "match_end",
          "room_host", "room_client"]
for st in states:
    g.state = st
    g.title_t = 1.2
    g.net_mode = "local"
    if st == "fight":
        g.fighters[1].ai = True
        for i in range(12):
            mod.update_fight(g, 0.016)
    try:
        mod.render(mod.R_SURF, g)
        print("render", st, "OK")
    except Exception as e:
        print("render", st, "FAIL:", type(e).__name__, e)

# 联机选角/房主/客户端分支
g.net_mode = "host"
g.state = "select"
mod.render(mod.R_SURF, g)
print("render select host OK")
g.net_mode = "client"
mod.render(mod.R_SURF, g)
print("render select client OK")

# 悬停选角提示面板
g.net_mode = "local"
mod.mouse_pos = (300, 150)
mod.render(mod.R_SURF, g)
print("render select hover OK")

print("RENDER SMOKE DONE")
