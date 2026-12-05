# 街头对决 Street Duel —— 反编译还原源码基线

- 仓库：https://github.com/180lisilence/street-duel
- 官网（GitHub Pages）：https://180lisilence.github.io/street-duel/
- 成品下载：https://github.com/180lisilence/street-duel/releases/latest

本目录是从已打包的 `街头对决.exe`（PyInstaller 单文件，内嵌 Python 3.13，pygame + socket/threading，端口 34567）还原出的可二次开发 Python 源码基线。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `street_duel.py` | 单文件源码基线：常量、数据表、Fighter 状态机、命中/物理、特效投射物、AI/网络/键鼠输入、菜单/选角/难度/房间/对局/结算界面、事件循环与渲染分发 |
| `config.json` | 可调机制参数外置配置（缓冲/取消/顿帧/防御值/投技/完美格挡/倒地硬直/AI 反应等），缺失或损坏时回退代码默认值 |
| `使用说明.txt` | 原版玩法、键位、角色与规则的权威口径 |
| `街头对决.exe` | 原始成品，只读基准，不作为开发产物 |
| `_src/` | 反汇编转储、数据表、回归/自检/冒烟脚本（溯源与回归用，运行时不依赖） |

## 运行

```bat
pip install pygame
python street_duel.py
```

- 窗口 960×540，可拖动缩放，F11 全屏，F2 联机切键位，F3 帧数据调试面板，M 键静音开关。
- 三种模式：本地双人对战、匹配训练（AI 三档）、局域网联机（房主建房间 / 客人输 IP）。
- 规则：两局先胜，每局限时 60 秒；血量 100；能量随时间缓慢回复，命中/格挡/受击攒能量，技能约耗 1/3，满能量放必杀。

## 战斗机制（本轮补全）

- **帧数据**：每招派生 startup/active/recovery 帧段与 on-block/on-hit 攻防差值，F3 面板实时查看。
- **输入缓冲与取消**：出招支持 5 帧预输入缓冲；普攻后摇进入取消窗口可接技能/必杀。
- **连击与受击**：连段计数、累计伤害 HUD 展示；浮空追打有 juggle 段数上限；受击浮空落地后进入短暂倒地，起身再行动。
- **防御深度**：站防/蹲防区分上下段；防御值连续格挡消耗，归零破防硬直；防守瞬间命中触发完美格挡（免耗防御值、额外减伤并给对手硬直）。
- **投技与拆投（A7）**：grab 类近身投技无视格挡；被投近身窗口内同步按普攻/技能可拆投相碰，双方弹开免投技伤害。
- **受身（A8 tech）**：被击飞/倒地硬直窗口内按跳跃可受身，提前脱离倒地硬直并离地落地，每段被击一次机会。
- **复合指令（A9）**：技能/必杀支持方向轨迹识别（前向四分之一圆 →↓↘ + 按键）；默认 `simple_motion=True` 一键简化，可在 `config.json` 关闭强制指令。
- **版边反弹（D3）**：角色贴墙不再滑墙，水平速度按反弹系数反向弹回；近身推挤与突进位移同样受边界约束。
- **确定性（C3）**：状态下发/还原对位置、血量、能量、防御值、计时统一定点取整，避免跨端二进制浮点尾差累积漂移。
- **联机健壮性（C1/C2/C4）**：远端输入经固定帧数延迟缓冲；环形状态快照供回滚模拟桩位；心跳 ping/pong 计时 RTT 与超时判定。
- **打击感**：命中顿帧（hit-stop）、轻重分层震屏与火花、命中冲击环特效；音量档位与菜单/对局分段 BGM 开关。
- **训练场（D5）**：AI 对手被击倒后自动复位满血回中距离，R 键手动复位；E 开关无限能量，T 开关帧表与连段伤害浮层。
- **AI（B3）**：三档难度多因子打分（距离/血量/能量/对方忙闲/浮空追打），含逼防投择、跳压、倒地/破防压制路径，受击硬直时倾向接技能/必杀形成连段。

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
- 无头自动化回归集（物理/命中/连击/防御/破防/投技/完美格挡/倒地/缓冲/帧段/序列化往返/AI/训练场/版边反弹/复合指令/定点化往返）：`python _src/regression.py`
- 打包前自检（语法/符号/角色表/配置对齐/实例化）：`python _src/preflight.py`
- 平衡数据基准报告（B4，自动导出全角色伤害/帧数/能量/离散度到 `_src/balance_baseline.md`）：`python _src/balance_report.py`
- 真实 pygame 无头验收（`SDL_VIDEODRIVER=dummy`，不弹窗）：`python _src/smoke_real.py`
- 导出各状态帧：`python _src/shots.py`（输出到 `_src/shots/`）

## 仍需真机/真人或双机实测的缺口

以下无法在单机无头环境闭环，属后续验收项：

- 双人同屏按键手感、连段节奏与 AI 对战平衡。
- 两台机器同一局域网下的联机连通性、丢包/延迟表现（当前为 host 权威全状态下发，已加心跳超时断线判定与状态定点化；延迟型输入补偿、回滚预测仍待双机环境验收）。
- 重新打包 exe 后的实际运行表现。
- 角色动画为参数化人形（按姿态摆四肢），未做原版逐帧精灵动画；场景互动物、立绘/图标等美术资源需外部素材补充。

## 溯源目录 `_src/`

- `street_duel.pyc`：主模块字节码（marshal code object，反汇编基准，只读）。
- `tables.json` / `top_tables.json`：从顶层 BUILD 序列求值提取的角色/技能/造型表。
- `REF.txt`、`z_net.txt`、`z_net2.txt`、`z_sfx.txt`、`z_render.txt`、`z_top.txt`：fresh 反汇编转储。
- `dump_*.py`：转储脚本；`smoke*.py`、`shots.py`：回归与截帧脚本。
