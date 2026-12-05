# -*- coding: utf-8 -*-
"""真实 main 循环无头冒烟：dummy 驱动，init 后跑若干帧，验证事件/渲染/缩放不崩。"""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
import importlib.util, pygame

SRC = r"E:\new-address\18-街头对决\street_duel.py"
spec = importlib.util.spec_from_file_location("street_duel", SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

pygame.init()
screen = pygame.display.set_mode((mod.W, mod.H), pygame.RESIZABLE)
mod.R_SURF = pygame.Surface((mod.W, mod.H))
g = mod.Game()

# 模拟主循环 5 帧，覆盖各状态
for st in ["menu", "train_diff", "select", "fight", "match_end",
           "room_host", "room_client"]:
    g.state = st
    g.title_t = 1.2
    if st == "fight":
        g.fighters[1].ai = True
    for _ in range(3):
        mod.step(g, 0.016)
        mod.render(screen, g)
    print("main-loop", st, "OK")

# 模拟一次 resize 分支
mod.win = (1280, 720)
g.state = "fight"
mod.render(screen, g)
print("resize render OK")

pygame.quit()
print("MAIN SMOKE DONE")
