<h1 align="center">SeedScopePytest</h1>

<p align="center"><strong>按相同种子复现一个 pytest 节点，再逐阶段对比。</strong></p>

<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong> · <a href="examples/">示例</a> · <a href="tests/">测试</a></p>

<p align="center"><img src="assets/banner.zh-CN.svg" alt="基础种子 42 和示例节点 ID 对应 32 位整数 1955663395。" width="960"></p>

**安装后一分钟复现** · 用基础种子 `42` 重跑[标记测试](examples/test_demo.py)，与[既有记录](examples/receipt.json)逐项比较。下方显示比较命令打印的最后一行。

```bash
python -m pytest -q --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt replay.json
python seedscopepytest.py --compare examples/receipt.json replay.json
```

```text
MATCH  common=1  missing=0  added=0  changed=0  session_changed=False
```

`MATCH` 表示记录的阶段结果与种子一致。两次完全相同的失败也会匹配。请保持 pytest 根目录相同，以免节点 ID 改变。

<p align="center"><img src="assets/badges.zh-CN.svg" alt="Python 3.11+ · 运行依赖 1 · 版本 0.1.0 · Ruff 0.17.8 · 许可 0BSD" width="531"></p>

[快速开始](#快速开始) · [集成方式](#集成方式) · [输入与输出](#输入与输出) · [命令行参考](#命令行参考) · [适用范围与限制](#适用范围与限制) · [开发与验证](#开发与验证)

## 为什么使用 SeedScopePytest

基础种子 `42` 和节点 ID `test_demo.py::test_replay` 会生成 `1955663395`，与随附记录一致。复现时请使用相同的 pytest 根目录，确保相对节点 ID 一致。

- 之前的测试多抽取了几个随机数。
- 单独重跑失败用例时，拿到的种子变了。
- 只有一个进程退出码，无法判断出错的是准备、执行还是清理阶段。

![两份记录的种子一致，三个阶段均通过，退出状态均为 0。](assets/concept.zh-CN.svg)

## 快速开始

在仓库根目录运行，使用 Python 3.11+ · `pytest>=8,<10`。

第一条命令预览种子，第二条命令运行标记测试，并把各阶段结果写入 `receipt.json`。

```bash
python -m pip install .
seedscopepytest --seed-scope 42 --node-id test_demo.py::test_replay
python -m pytest --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt receipt.json
```

![纯文本和 JSON 预览种子一致，实跑测试记录也与复现结果相符。](assets/demo.zh-CN.svg)

原始示例见[集成记录](examples/integration-receipt.json)。

## 集成方式

用 `@pytest.mark.seed_scope` 标记目标测试。夹具将十进制基础种子、空字节分隔符和 UTF-8 节点 ID 拼接后计算 SHA-256，取前四个字节，按大端读取为整数。测试前保存 Python 全局随机状态，在 finally 块中恢复。

```python
from seedscopepytest import seed_for
from random import Random

seed = seed_for(42, "test_demo.py::test_replay")
assert seed == 1955663395
print(Random(seed).random())
```

安装后由 `pytest11` 入口加载插件。[示例](examples/test_demo.py) 使用独立的 `random.Random(scope_seed)` 核对生成值。无需运行 pytest 即可通过 `python seedscopepytest.py --seed-scope 42 --node-id test_demo.py::test_replay` 预览种子。

安装完成后，可在工作流中加入这一步。

```yaml
- name: Run marked tests and save seeds
  run: python -m pytest --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt receipt.json
```

### 定位复现差异

把两份解析后的记录传入 `compare_receipts(before, after)`，或给比较命令添加 `--json`。每条 `changed` 记录按前后顺序给出两个种子和各阶段结果的变化。缺少阶段记为 null。`session` 记录基础种子及退出码变化。新增和缺失的节点 ID 分开列出，包括参数变化引起的节点名变化。

每份输入应为不超过 16,000,000 字节的 UTF-8 原始记录。重复键、无法由节点 ID 与基础种子推导出的种子均属输入错误。若测试在夹具初始化前跳过，即使尚未设置随机状态，也会记录预定种子和实际观察到的阶段结果。

## 输入与输出

| 字段 | 约束与含义 |
|---|---|
| `seed_scope` | 显式 pytest 标记。未标记用例得到的夹具值为 `None`。 |
| `scope_seed` | 标记用例得到 32 位无符号整数种子。 |
| `base_seed, exit_status` | 指定的基础整数种子与 pytest 会话退出码。 |
| `tests` | 以节点 ID 为键，记录 `seed` 与观察到的各阶段 `outcomes`。 |

```json
{
  "base_seed": 42,
  "exit_status": 0,
  "tests": {
    "test_demo.py::test_replay": {
      "seed": 1955663395,
      "outcomes": {
        "setup": "passed",
        "call": "passed",
        "teardown": "passed"
      }
    }
  }
}
```

## 命令行参考

| 参数 | 作用 |
|---|---|
| `pytest --seed-scope INT` | 基础整数种子，默认 0。 |
| `pytest --seed-receipt FILE` | 会话结束后写入 JSON 结果。 |
| `--node-id ID` | 独立命令行预览单个节点，可配合 `--seed-scope` 与可选的 `--json`。 |
| `--compare BEFORE AFTER` | 核对两份原始 JSON 记录。加 `--json` 获取逐节点细节。 |
| `--version` | 显示版本号。 |
| `-h, --help` | 查看参数和用法。 |

| 退出码 | 含义 |
|---|---|
| `0` | 种子预览成功、两份记录一致或 pytest 测试通过。 |
| `1` | 两份记录存在差异，或 pytest 检测到测试失败。 |
| `2` | 种子预览参数或输入记录无效。pytest 的其他会话状态请查看记录。 |

## 适用范围与限制

请使用串行 pytest，不支持启用 xdist 并发。仅恢复 Python 模块级 `random` 状态。NumPy、Torch、独立生成器、子进程和线程需另行控制。每次运行会覆盖指定记录文件。

## 开发与验证

请在独立环境中运行，并确保 `dist/` 为空。[CI](.github/workflows/ci.yml) 覆盖 Linux、Windows 和 macOS 上的 Python 3.11、3.12。

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python -m pip install dist/*.whl
python -m unittest discover -s tests -v
python tools/check_release.py
```

上面的 wheel 通配符适用于 Bash。在 PowerShell 中请填写生成的 wheel 文件完整路径。

[贡献说明](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/SeedScopePytest/actions/workflows/ci.yml)

## 许可证

[0BSD](LICENSE)
