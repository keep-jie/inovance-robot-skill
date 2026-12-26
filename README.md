# 汇川 Robot Skill · 点位引用复核

**两个点都叫“星幕”，你怎么知道程序选对了哪一个？**

把基准、修改后的草案和单独写好的变更单放在一起，按 ID 核对。即使目标点存在、显示名也对，工具仍能发现步骤选错了对象。适合想在程序评审时先核对点名和引用关系的人。

**v0.1.0-rc.3 · 离线预览**　独立社区项目，与厂商无隶属关系。当前只支持自定义 JSON 表，不能直接打开或生成 InoRobotLab 原生工程。采用 [MIT 许可证](LICENSE)，署名 keep-jie。

## 不装软件，先试一道题

假设你负责纸月展厅。开场从序厅移到东侧星幕，观月继续使用西侧星幕。表里的两个星幕显示名完全相同。

| 步骤 | 原值 | 修改后的草案 |
| --- | --- | --- |
| 开场 | `foyer` | `moon-west` |
| 观月 | `moon-west` | `moon-west` |

<details>
<summary>点开看答案 · 哪一行要改，哪一行不能动？</summary>

只改开场的 `cue-open.target`，将错误草案中的 `moon-west` 改成 `moon-east`。观月的 `cue-show.target` 必须保留 `moon-west`。如果批量替换所有步骤的目标，两行会一起变动，第二行会被报为多改。

</details>

## 第一次运行

1. 拿到 ZIP 后请先**全部解压**。若从 GitHub 获取，在项目首页选择 **Code → Download ZIP**。
2. 进入能同时看到 `README.md`、`SKILL.md`、`examples` 与 `scripts` 的文件夹。需要 Python 3.10 或更高版本，无需安装任何第三方库。
3. Windows 在此文件夹的地址栏输入 `powershell` 并回车。先输入 `py -3 --version`。若找不到 `py`，试 `python --version`，之后把命令开头的 `py -3` 换成 `python`。macOS 或 Linux 在这个文件夹打开终端，用 `python3 --version` 确认。若均不可用，先安装 Python 3.10 或更高版本并重新打开终端。

**Windows**

```powershell
py -3 -B -X utf8 scripts/check.py --demo
```

**macOS 或 Linux**

```sh
python3 -B -X utf8 scripts/check.py --demo
```

**看到最后一行“演示符合预期 5/5”就跑通了。** 前三次拦截是故意放入的错例。下面每一步都按系统列出了命令，**只复制与你的系统对应的那一条**。

| 情形 | 应看到的结果 | 复核位置 |
| --- | --- | --- |
| 选了西侧星幕 | 拦截 · 同名错引 | 开场的目标 ID |
| 仍选序厅 | 拦截 · 漏改 | 开场的原值 |
| 选了不存在的北侧点 | 拦截 · 引用缺失 | 目标点清单 |
| 只确认了部分变更范围 | 待核 · 依据不全 | 变更单覆盖范围 |
| 仅把开场改至东侧 | 符合 | 全部七个字段 |

## 查看错误和修正

### 第一步 · 检查错误草案

**Windows**

```powershell
py -3 -B -X utf8 scripts/check.py examples/base.json examples/wrong.json examples/plan.json
```

**macOS 或 Linux**

```sh
python3 -B -X utf8 scripts/check.py examples/base.json examples/wrong.json examples/plan.json
```

```text
[拦截] paper-moon r1 → r2 · 检查 7 个字段
  cue-open.target  原值 "foyer"  草案 "moon-west"  要求 "moon-east"
  同名错引，基准中两个点同名但 ID 不同
```

### 第二步 · 保留基准和变更单，只换成修正版

看到“符合”就表示七个字段均满足清单。

**Windows**

```powershell
py -3 -B -X utf8 scripts/check.py examples/base.json examples/fixed.json examples/plan.json
```

**macOS 或 Linux**

```sh
python3 -B -X utf8 scripts/check.py examples/base.json examples/fixed.json examples/plan.json
```

```text
[符合] paper-moon r1 → r2 · 检查 7 个字段
```

需要程序读取结果时，在命令最后加 `--json`。单次核对的退出码为 0（符合）、2（拦截或输入无效）、3（仍待核实）。

对照 [错误草案](examples/wrong.json) 与 [修正草案](examples/fixed.json)，只有开场的目标不同。批量替换所有步骤中的西侧目标还会改坏观月步骤。请保留 [基准](examples/base.json) 和 [独立变更单](examples/plan.json) 供复查。

## 换成自己的三份表

先在别处准备符合[格式说明](references/format.md)的三份授权副本。第一份是修改前的基准，第二份是草案，第三份是提前独立写下的要求。没有完整要求时用 `partial`，不能把草案照抄为要求。请勿将工程原件上传到公开讨论区。

要练习这一步，在解压目录下新建名为“我的 复核”的文件夹。将 `examples` 里的 `base.json`、`fixed.json` 和 `plan.json` 复制进新文件夹，依次改名为 `基准.json`、`草案.json` 和 `变更单.json`。确保文件名只含一个 .json 后缀。终端仍停留在能看到 README 的那一层。

**Windows**

```powershell
py -3 -B -X utf8 scripts/check.py --project paper-moon "我的 复核/基准.json" "我的 复核/草案.json" "我的 复核/变更单.json"
```

**macOS 或 Linux**

```sh
python3 -B -X utf8 scripts/check.py --project paper-moon "我的 复核/基准.json" "我的 复核/草案.json" "我的 复核/变更单.json"
```

`--project` 只写一次，请用完整拼写。选择工程时，先从任务要求确认工程标识，再看三份文件的 `project` 是否一致。换用其他工程时，请将 `paper-moon` 改为你独立确认的工程标识，并替换三个路径。相对路径从终端当前目录开始计算。含空格的路径要逐个加英文双引号。优先使用完整路径，运行后再核对报告中的工程名和版本。若指定工程不符，请先排查是否选错副本。

| 遇到的提示 | 下一步 |
| --- | --- |
| 终端找不到 scripts/check.py | 回到能看到 scripts 文件夹的目录，确认已经解压 |
| 找不到第几份文件 | 检查所在目录、双引号和隐藏的扩展名 |
| JSON 第几行第几列 | 核对该位置及上一行的逗号、双引号和括号 |
| 工程不一致 | 核对三份文件的 project，再核对命令中的 --project。不同工程请分开检查 |
| target 格式错误或引用缺失 | 填写 points 里的 id，例如 moon-east。同名的“星幕”不能区分两个点 |
| 已改对仍待核 | 对照“依据覆盖”查看还缺多少项。局部清单仍须补齐独立依据 |

### 为什么扫描了 7 个字段，仍然待核？

按[局部变更单示例](references/format.md)明确要求改开场、保留观月。用修正版核对时会看到以下内容。

```text
[待核] paper-moon r1 → r2 · 检查 7 个字段
  依据覆盖 2/7 个字段，未覆盖 5 个
  已按要求保留 cue-show.target = "moon-west"
  变更单只覆盖部分范围，需补齐依据
```

如果删去保留观月的要求，依据覆盖会降到 1/7。草案没改动这一项，也无法证明你确实要求保留它。

## 交给 AI 复核

先用编程助手打开解压后的整个文件夹，确认助手可以读取 [SKILL.md](SKILL.md) 和同级脚本。在输入框粘贴下面的提示词即可，不要求事先全局安装。只有聊天能力时，可阅读样例，但不要将其当成实际运行结果。

> 按 SKILL.md 先检查 examples/wrong.json，再检查 examples/fixed.json。两次都用 examples/base.json 和 examples/plan.json。告诉我哪个步骤指错了、应改成什么、哪个同名引用必须保留。不要改文件。

使用自己的数据前先读 [输入格式与判定规则](references/format.md)。三个文件都使用项目自定义 JSON。只用有权处理的最小数据，先核对变更单来源。核对脚本没有主动发起网络请求的代码，不修改输入或操作设备。请选择本机磁盘文件，避开网络共享和同步目录。使用 AI 助手前，另行确认其数据处理设置。报告可能包含输入标识和名称，请勿把现场内容发到公开讨论区。

## 能力边界

本版只核对表内的名称和步骤引用。没有厂商原生工程解析、程序生成、API 或 MCP 接口，也不涉及坐标、轨迹、PLC 联调或机器人控制。输出“符合”只说明这些字段符合给定变更单。工具无法证明变更单本身正确，也无法判定运动安全。

## 自测与反馈

**Windows**

```powershell
py -3 -B -X utf8 -m unittest discover -s tests -v
```

**macOS 或 Linux**

```sh
python3 -B -X utf8 -m unittest discover -s tests -v
```

查看 [版本记录](CHANGELOG.md) 和 [虚构复现模板](CONTRIBUTING.md)。
