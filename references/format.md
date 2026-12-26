# 三份输入如何配对

以 [基准](../examples/base.json)、[草案](../examples/wrong.json)、[独立变更单](../examples/plan.json) 为例。命令行顺序固定。使用本地普通文件，每份为 UTF-8 JSON，可带 BOM，上限 1,000,000 字节。禁止多余字段、缺项、重复键和替代类型。

## 基准与草案

| 字段 | 内容 |
| --- | --- |
| project | 工程标识，三份输入相同 |
| version | 当前表版本，基准和草案版本必须不同 |
| points | 非空数组，每项仅含 id、name |
| steps | 非空数组，每项仅含 id、name、target。target 指向本表中的一个点 ID |

工程、版本、ID 和引用使用 1 至 64 个 ASCII 字符，以英文字母或数字开头，后续还可用短横线、下划线和点。区分大小写。名称为 1 至 80 个可打印字符，采用 Unicode NFC 形式，首尾无空白。名称可以相同，点与步骤的 ID 在同一表中必须全局唯一。

一个文件只表达一个工程下一个明确范围，双方的 ID 必须稳定且含义一致。允许调整点的行序。步骤必须保持原顺序。增删行、变更 ID 集合、改变步骤次序均超出本版范围。工具不能识别外部对象被换成新对象后沿用旧 ID 的情况。

## 变更单

先从独立要求录入变更单，再核对草案。不要根据草案填写预期。

- `project` 与两表相同。`source` 对应基准版本，`destination` 对应草案版本。
- `coverage` 仅可取 `complete` 或 `partial`。仅在已明确列全本范围所有变更时使用 complete。未列字段必须保持原值。partial 时未列字段的预期未知，即使没发现变化也待核。
- `changes` 是数组。每项只含 `id`、`field`、`old`、`expected`。每个 ID 和字段组合最多一条。可改点或步骤的 name，也可改步骤的 target。old 须等于基准原值。完整清单中 expected 须不同于 old。新目标须为已存在的点 ID。
- 允许空数组。完整清单下表示所有字段都应保持，若 coverage 为 partial 且 changes 为空，则仅列出观察到的差异，整体仍待核。完全缺少独立变更单时，先索取依据。

## 局部要求中的保留项

例如只知道“开场改到东侧，观月必须保持西侧”，其他要求仍待核实。在变更单里使用下面的局部清单。只有 partial 允许把 old 与 expected 填成同一个值，表示明确保留。

```json
{
  "project": "paper-moon",
  "source": "r1",
  "destination": "r2",
  "coverage": "partial",
  "changes": [
    {"id": "cue-open", "field": "target", "old": "foyer", "expected": "moon-east"},
    {"id": "cue-show", "field": "target", "old": "moon-west", "expected": "moon-west"}
  ]
}
```

此时即使已知要求全部符合，总体仍待核。若误改明确保留的观月步骤，则报告 `keep_changed` 并拦截。即使列满所有字段，只要仍标记 partial，就需独立确认范围是否完整。不要为得到通过而把 partial 改成 complete。

## 看懂报告

```sh
python3 -B -X utf8 scripts/check.py examples/base.json examples/wrong.json examples/plan.json --json
```

Windows 可将命令开头的 `python3` 换成 `py -3`。附加一次 `--project 工程标识` 可以限定三份表所属的工程，不接受重复选项或缩写。核对自备数据时建议始终指定。相对路径按启动命令时的当前文件夹解释，不会在别处搜寻同名数据。这个选项不能与 `--demo` 一起用。

| 退出码 | status | 含义 |
| --- | --- | --- |
| 0 | pass | 清单完整且所查字段符合 |
| 2 | blocked | 输入无效或查到明确问题 |
| 3 | pending | 没查到明确问题，但仍缺部分依据 |

`findings` 是问题列表。能比较时还会返回工程、版本与 `checked`。每个点检查一个名称，每个步骤检查名称和目标，共三点两步骤时为七个字段。无法开始比较时，先报告首个 `invalid`，更正输入后重跑。重复指定工程、缩写、文件个数不对或漏填工程 ID 时，加 `--json` 会返回 `blocked` 和 `invalid`，退出 2。若进程没有返回有效报告，请按未验证处理。

| 报告字段 | 怎么读 |
| --- | --- |
| `coverage` | 沿用变更单的 complete 或 partial。partial 始终不能判为符合 |
| `checked` | 扫描过的字段总数，与依据是否齐全无关 |
| `covered` | 有明确要求的字段数，含违反要求的字段。完整清单对未列项要求保持原值，局部清单仅计算列出的字段 |
| `preserved` | 局部清单中明确要求且实际保留的字段，每项有 id、field、value。完整清单返回空数组 |

例如上方局部清单与修正版比较，扫描 7 项，依据覆盖 2 项，其余 5 项待核。观月若被改动，会出现 keep_changed，并从 preserved 中移除。

- `same_name` 表示错选了基准里与要求点同名的另一个点。`wrong` 表示其他错改，`missed` 表示仍为原值，`extra` 表示完整清单外的改动。
- `broken` 表示草案引用不存在的点，优先于其他字段诊断。`partial` 表示范围不全，`unverified` 表示未覆盖字段发生了变化，要求值为 `null`。任何已知错误均使整体拦截。
- 正常完成演示时，`--demo --json` 返回五项演示结果组成的数组，含标题、是否命中预期及报告。只有全部命中时退出 0。若演示文件缺失、无法解析或结构无效，命令返回单个错误对象（`status` 为 `blocked`，首项诊断为 `invalid`），退出 2。单独核对一个草案时不要加 `--demo`。

脚本只核对显式给出的名称和引用。工程版本和变更依据的真实性仍需自行核实。
