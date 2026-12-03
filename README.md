# 街头对决 Street Duel —— 反编译还原源码基线

- 仓库：https://github.com/180lisilence/street-duel
- 官网（GitHub Pages）：https://180lisilence.github.io/street-duel/
- 成品下载：https://github.com/180lisilence/street-duel/releases/latest

本目录是从已打包的 `街头对决.exe`（PyInstaller 单文件，内嵌 Python 3.13，pygame + socket/threading，端口 34567）还原出的可二次开发 Python 源码基线。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `street_duel.py` | 单文件源码基线：常量、数据表、Fighter 状态机、命中/物理、特效投射物、AI/网络/键鼠输入、菜单/选角/难度/房间/对局/结算界面、事件循环与渲染分发 |
| `使用说明.txt` | 原版玩法、键位、角色与规则的权威口径 |
| `街头对决.exe` | 原始成品，只读基准，不作为开发产物 |
| `_src/` | 反汇编转储、数据表、辅助/冒烟脚本（溯源与回归用，运行时不依赖） |

## 运行

```bat
pip install pygame
python street_duel.py
```

- 窗口 960×540，可拖动缩放，F11 全屏，M 静音，F2 联机切键位。
- 三种模式：本地双人对战、匹配训练（AI 三档）、局域网联机（房主建房间 / 客人输 IP）。
- 规则：三局两胜，每局限时 60 秒；血量 100；能量自动回复，命中/格挡/受击攒能量，技能约耗 1/3，满能量放必杀。

## 已按字节码还原的部分

- 全局常量：`W/H/GROUND/GRAV/ROUND_TIME/ROUNDS/ENERGY_MAX/ENERGY_REG/ENERGY_HIT/ENERGY_BLOCK/PORT_BASE/SR` 等。
- 8 名角色属性、三段普攻、技能/大招参数与名称、描述、AI 三档（`_src/tables.json` 可对照）。
- Fighter 状态机：idle/walk/jump/guard/attack/skill/super/hit/ko/win；受击硬直、格挡减伤、KO 落地、能量增减。
- 命中判定（射程/高度/弹道）、击退/眩晕、投射物、残影、火花粒子、飘字、屏幕震动。
- 输入层：本地 P1/P2、AI 决策、网络输入位掩码（按住位 + 边沿位）。
- 联机协议：行分隔 JSON；NetHost/NetClient 收发、hello/join/pick/start/state；`to_state_dict` 序列化往返。
- 界面渲染：场景（夜空/楼群/街灯/招牌）、参数化人形、HUD（血条/残影血/能量条/胜场点/计时）、菜单、难度卡、选角卡片与悬停详情面板、房间主机/客户端、回合与结算覆盖层。

## 验证方式

- 编译：`python -m py_compile street_duel.py`
- 逻辑无头冒烟（stub pygame）：`python _src/smoke.py`、`python _src/smoke2.py`
- 渲染无头冒烟（stub pygame）：`python _src/smoke_render.py`
- 真实 pygame 无头验收（`SDL_VIDEODRIVER=dummy`，不弹窗）：`python _src/smoke_real.py`
- 导出各状态帧：`python _src/shots.py`（输出到 `_src/shots/`）

## 仍需真机/真人或双机实测的缺口

以下无法在单机无头环境闭环，属后续验收项：

- 双人同屏按键手感、连段节奏与 AI 对战平衡。
- 两台机器同一局域网下的联机连通性、丢包/延迟表现。
- 重新打包 exe 后的实际运行表现。
- 角色动画为参数化人形（按姿态摆四肢），未做原版逐帧精灵动画；个别技能/大招的演出特效可继续细化。

## 溯源目录 `_src/`

- `street_duel.pyc`：主模块字节码（marshal code object，反汇编基准，只读）。
- `tables.json` / `top_tables.json`：从顶层 BUILD 序列求值提取的角色/技能/造型表。
- `REF.txt`、`z_net.txt`、`z_net2.txt`、`z_sfx.txt`、`z_render.txt`、`z_top.txt`：fresh 反汇编转储。
- `dump_*.py`：转储脚本；`smoke*.py`、`shots.py`：回归与截帧脚本。
