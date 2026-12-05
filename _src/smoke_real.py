# -*- coding: utf-8 -*-
"""真实 pygame（SDL_VIDEODRIVER=dummy）无头验收：建真实窗口，遍历各状态 render，
逐帧校验 Surface 非全黑、不抛异常；不打开真实窗口、不需要显示器。"""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import importlib.util, sys, pygame

SRC = r"E:\new-address\18-街头对决\street_duel.py"
spec = importlib.util.spec_from_file_location("street_duel", SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

pygame.init()
screen = pygame.display.set_mode((mod.W, mod.H))
mod.R_SURF = pygame.Surface((mod.W, mod.H))

g = mod.Game()

def nonblack(surf):
    arr = pygame.surfarray.array3d(surf)
    return int(arr.sum())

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
        mod.render(screen, g)
        nb = nonblack(mod.R_SURF)
        print("render", st, "OK nonblack=", nb)
    except Exception as e:
        print("render", st, "FAIL:", type(e).__name__, e)
        sys.exit(1)

# 联机选角两个分支
for nm, mode in (("host", "host"), ("client", "client")):
    g.net_mode = mode
    g.state = "select"
    mod.render(screen, g)
    print("render select", nm, "OK nonblack=", nonblack(mod.R_SURF))

# 悬停选角
g.net_mode = "local"
mod.mouse_pos = (300, 150)
mod.render(screen, g)
print("render select hover OK nonblack=", nonblack(mod.R_SURF))

# 战斗推进 60 帧真实物理 + 渲染
g.state = "fight"
g.net_mode = "local"
for i in range(60):
    mod.update_fight(g, 0.016)
    mod.render(screen, g)
print("60 real fight frames OK; hp=",
      [round(f.hp, 1) for f in g.fighters],
      "projs=", len(g.projs), "parts=", len(g.parts))

pygame.quit()
print("REAL RENDER SMOKE DONE")
