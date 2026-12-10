# JC4004 Tablut — 我们的 bot

一个 Tablut（9×9 tafl）对弈程序。**提交文件是项目根目录下的 `Team28.py`**；它由 `src/` 下的
七个模块拼接而成，从不手工编辑。

所有规则都用普通的条件分支写成；思考的部分是带置换表和迭代加深的 alpha-beta 搜索。

---

## 状态（2026-12-10）

| 项目 | 数值 |
|---|---|
| 规则交叉校验 | **300 局 × 60 手，0 处差异** |
| 着法完备性 | 3 个局面，每个 68 个合法着法，集合完全一致（无遗漏） |
| 对随机 bot | 2 局 2 胜（作为进攻方 13 手，作为防守方 26 手） |
| 节点速率 | 约 **26 万节点/秒** |
| 搜索深度 | 1.0 s 预算 → 平均 4.2；1.5 s → 多数局面 5，开局 4 |
| 对局长度 | 20 s 限制下约 30 回合 / 60 手 / 14.5 s |
| 构建 | 691 行，sha1 `1cc09ce484cd` |
| 环境 | Python 3.12.7 `.venv`，torch 2.5.1+cu121（CUDA 12.1），RTX 4060 Laptop，8.2 TFLOP/s fp32 |

---

## 快速开始

**解释器：Python 3.12**（评测环境跑 3.12；本机 `.venv` 是 CPython 3.12.7，下面所有命令都能写成
`.venv\Scripts\python.exe <脚本>`）。

```
python build.py                        # 从 src/ 重新生成 Team28.py
python tools\verify_rules.py 300 60    # 规则交叉校验
python tools\play_test.py 4            # 与随机 bot 对局
python tools\selfplay.py 2 20          # 同一个 bot 执两方
```

VS Code：`Ctrl+Shift+P` → `Python: Select Interpreter` → `Python 3.12 (.venv)`，然后对上面的
任意脚本按 `Ctrl+F5`。

**不要对 `Tablut.py` 按 F5** —— 它的 `__main__` 写死了 `Team00`（官方交互示例玩家），不是我们的 bot。

---

## 依赖与 CUDA

需要 Python **3.12**（评测环境跑 3.12；本机 `.venv` 是 3.12.7）。`requirements.txt` 保留官方
pin，装的是 CPU/默认源的 torch，因此有没有显卡都能用：

```
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
```

要用 GPU，先单独装三个 CUDA 12.1 的 wheel，再装清单里其余的包。`requirements.txt` 里的
`torch==2.5.1` 会被已安装的 `2.5.1+cu121` 满足，所以不会被降级：

```
.venv\Scripts\python.exe -m pip install --no-cache-dir torch==2.5.1+cu121 torchvision==0.20.1+cu121 torchaudio==2.5.1+cu121 --index-url https://mirror.sjtu.edu.cn/pytorch-wheels/cu121 --extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
.venv\Scripts\python.exe tools\check_cuda.py      # 必须打印 "ok"
```

这些 wheel 的官方源是 `https://download.pytorch.org/whl/cu121`；上面的命令改用 SJTU 镜像，
只是因为官方源在这台机器上只有约 0.3 MB/s。wheel 的哈希与官方一致（`torch 473d7625…`、
`torchvision 12b76493…`、`torchaudio 80400d75…`），所以镜像不可能换成别的构建。

TensorFlow 在 Windows 原生环境下只有 CPU 版（2.11 之后就没有官方 GPU 构建了），所以这里唯一的
GPU 路径是 torch。`tools\check_cuda.py` 检查的正是这一点：打印三个 torch 版本、CUDA 构建、
可见的显卡，并在 CPU 和 GPU 上各跑一次预热后的 2048² matmul（本机实测：约 40 ms 对 2.1 ms，
约 19 倍，8.4 TFLOP/s）。

---

## 目录结构

```
jc4004-tablut/
├─ Team28.py          提交文件，由 build 生成，从不手改
├─ build.py           拼接 src/*.py，打印行数和 sha1
├─ Tablut.py          官方裁判，只读
├─ Team00.py          官方示例玩家，只读
├─ requirements.txt   官方依赖清单（pin 不变，UTF-8 + 注释头）
│
├─ src/               开发源码，数字前缀 = 拼接顺序，模块之间不 import
│   ├─ 00_header.py   常量、权重、上限
│   ├─ 10_board.py    格子编码、邻接与射线表、Zobrist 键
│   ├─ 20_rules.py    着法生成、提子结算、O(1) 终局判定
│   ├─ 30_eval.py     特征提取与线性打分（唯一评估入口）
│   ├─ 40_search.py   negamax + alpha-beta + 置换表 + 排序 + 迭代加深
│   ├─ 50_policy.py   重复局面处理、开局库与残局钩子（基本为空）
│   └─ 90_player.py   Player 类：两个入口、计时、兜底、新对局检测
│
├─ tools/
│   ├─ verify_rules.py    交叉校验：我们走的每一步都被接受（抓非法着法）
│   ├─ check_complete.py  完备性：所有合法着法都被生成（抓漏着）
│   ├─ play_test.py       与随机 bot 打整局：胜负与耗时
│   ├─ selfplay.py        自己左右互搏，用肉眼看过程
│   ├─ league.py          两个选手、两个角色、锦标赛计分并写 JSON 记录
│   └─ check_cuda.py      检查 torch 的 CUDA 构建，实测 CPU/GPU matmul
│
├─ versions/          冻结快照
│   └─ v0.1-2026-12-05.py    之前的单文件实现，回滚点
├─ docs/              内部规划与问题记录
└─ archive/           已废弃的脚本，留作参考，不参与构建
```

---

## 开发规则

1. **只改 `src/`。** 改完跑 `python build.py`，它会打印 sha1。`Team28.py` 是产物，手改会被下一次
   构建覆盖。
2. **模块之间不要 import。** 拼接后它们共享同一个命名空间，import 会打乱解析顺序。
3. **测试跑构建产物**（根目录的 `Team28.py`），不跑 `src/`。这样测过的就是交上去的。
4. **`features()` 是契约。** 它返回定长 tuple，顺序固定。新特征只能加在末尾；插在中间会让已经
   采集的自对局数据全部失效。

---

## 各个测试证明了什么

| 脚本 | 证明 | 失败意味着 | 建议频率 |
|---|---|---|---|
| `verify_rules.py` | 框架接受我们走的每一步 | 非法着法，直接判负 | 任何规则改动后 200+ 局 |
| `check_complete.py` | 我们没有漏掉合法着法 | 不会判负，但搜索少一条分支 | 任何着法生成改动后 |
| `play_test.py` | 能赢弱对手且不超时 | 拿不到分 | 任何搜索改动后 |
| `selfplay.py` | 没有明显崩坏的着法 | 肉眼可见的乱走 | 每次改动后扫一眼 |
| `league.py` | A 版本强于 B 版本 | 改动没有证据，也给不出消融表 | 保留任何调参改动之前 |

`verify_rules` 和 `check_complete` 是互补的：一个抓我们凭空造出来的着法，另一个抓我们漏掉的
着法。**两个都要跑。**

---

## 已知问题（只适用于 Windows 机器）

**1. 这台机器会随机破坏进程内存。** 症状是偶尔在不可能出错的行上抛
`TypeError: 'int' object is not iterable`，有时直接硬崩（exit 139）。

在四个互相独立的 Python 构建上都能复现（3.13.17 系统版、3.13.12 托管版、3.12.10 全新解压、
3.14），而 Node 跑同样的负载没事，普通文件夹和云同步文件夹的失败率也一样。**不是代码的问题，
也不是解释器的问题。**

后果：在这台机器上"跑了二十次没崩"什么都说明不了。提交前要在另一台机器上跑
`verify_rules 2000` 和 `play_test 20`。

**2. `_budget` 里的 `55` 高估了约 1.8 倍。** `self.plies` 只数我们自己的着法，实测一局约 30 手，
所以除以 55 只花掉每手时间预算的一半左右。改成 32 左右就能让每手用满 1.6 s 的上限，大约值半个
ply。**改之前先在稳定的机器上重新测量。**

**3. `_is_new_game` 可能误判。** 它根据"与上一张交回来的棋盘相差 2 到 6 个格子"来判断"新对局"。
如果框架复用同一个 `Player` 打多局，而新开局恰好与上一局终局相差 2 到 6 个格子，重置就会被跳过：
剩余时间不恢复，局面历史也不清空。跨组比赛会让这更容易发生。

**4. 还没有 `tools/league.py`。** 两个不同版本无法对比，也就出不了消融表。这是负责测量的人的第一
个任务。

**5. `50_policy.py` 基本是空的。** 重复局面在搜索里按 0 分处理；还没有开局库，也没有精确的残局求解。

**6. 这台机器上 pip 的默认缓存目录不可写。** `%LOCALAPPDATA%\pip\cache` 拒绝一切文件创建，
而 `tempfile` 在里面会 100% CPU 空转，所以普通的 `pip install` 在开始下载之前就卡死。
`.venv\pip.ini` 因此给这个 venv 设了 `no-cache-dir = true`；在 venv 之外要手动加
`--no-cache-dir`。

**7. `download.pytorch.org` 在这台机器上只有约 0.3 MB/s**（比 SJTU 镜像慢约 15 倍），而且它
2.4 GB 的 `torch` wheel 下到约 80 MB 就会卡住。所以上面的 CUDA 命令指向镜像；wheel 的 sha256
与官方完全一致。

---

## 分工

三条互不重叠的线，各自拥有自己的文件和自己的一项指标：

| 角色 | 拥有 | 职责 | 指标 |
|---|---|---|---|
| **A 速度** | `10_board` `20_rules` `40_search` `50_policy` | 位棋盘、着法生成、置换表、排序、PVS | 节点/秒、有效深度 |
| **B 精度** | `30_eval` `00_header`（权重） | 特征集、分边权重、离线拟合 | 局面排序准确率 |
| **C 测量** | `tools/league.py` `tools/selfplay.py` `versions/` | 比赛执行器、自对局数据、消融表 | 双向胜率不下降 |

三条规则：

- **进攻和防守不拆分代码路径。** 它们共用一套搜索，只有权重不同。`evaluate` 末尾按 `side` 翻转
  就是全部的区别。
- **两个方向都要测。** 20 个种子 × 各打一局进攻和一局防守。只测一边，会得到一个当进攻方是怪物、
  当防守方没用的 bot。
- **每天收工前把快照冻结进 `versions/`。** 否则第二天早上没人能回答"昨天的版本有多强"。

---

## 提交前检查清单

```
python build.py                       # 记下 sha1
python tools\verify_rules.py 2000 60  # 必须是 0 处差异
python tools\check_complete.py 5      # 必须全部 "ok"
python tools\play_test.py 20          # 不能输，不能超时
```

- 确认 `Team28.py` 与 build 打印的 sha1 一致
- 确认 `src/`、`tools/`、`versions/` 没有被打包（只提交 `Team28.py`）
- 确认 `Tablut.py` / `Team00.py` 未被修改，且 `requirements.txt` 与课程原始文件的差别只有
  UTF-8 编码和注释头（pin 完全一致）

---

2026-12-10
