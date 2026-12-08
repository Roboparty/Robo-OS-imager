# 插件开发指南

烧录后端统一为 `IFlashProvider`。内置 `rockchip`、`sdcard` 两个 provider；其余厂商/工具以**外部插件**形式接入，无需改主程序。

## 目录与发现

- 插件根目录：`$ROBOOSIMAGER_PLUGINS`，默认 `<程序目录>/plugins/`。
- 每个插件一个子目录，含 `manifest.json`（可再放可执行/脚本）。
- 主程序启动时扫描 `manifest.json`；坏 manifest、`apiVersion` 不匹配会跳过（stderr 提示），不影响其它插件。
- 插件 `id` 与内置 provider 相同 → **替换**内置实现。

## manifest 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | provider 唯一标识 |
| `name` | 否 | 显示名 |
| `version` | 否 | 插件自身语义化版本，如 `0.1.0` |
| `apiVersion` | 是 | 主机契约版本，当前为 `1` |
| `kind` | 否 | `process`（默认）或 `command` |
| `exec` | process 必填 | 可执行文件名/路径（相对插件目录） |
| `interpreter` | 否 | 用解释器启动 `exec`，如 `python3` |
| `modes` | 是 | 支持的 mode 列表 |
| `platforms` | 否 | OS 白名单 `linux`/`windows`/`macos`；缺省=全部，不匹配则该插件被跳过 |
| `forms` | 否 | GUI 表单；缺省时每个 mode 给一个 `image` 字段 |
| `socs` | 否 | 该工具支持的全部 **SoC 型号**：`[{id,name,family?,bl?}]` |
| `soc` / `socName` | 否 | 主 SoC（单型号插件兼容） |
| `boards` | 否 | 内部版型目录：`[{id,name,soc?,socName?}]`（只用于默认值/BL 路径） |
| `deviceDefaults` | 否 | SoC / 版型 → 内部默认值；键 `"*"` 兜底 |
| `commands` | command 必填 | `mode → 步骤 → argv`，见下 |

`socs` / `boards` / `deviceDefaults` 示例：

```json
{
  "socs": [
    { "id": "rk3588", "name": "Rockchip RK3588" },
    { "id": "rk3568", "name": "Rockchip RK3568", "bl": false }
  ],
  "boards": [
    { "id": "orangepi5plus", "name": "Orange Pi 5 Plus", "soc": "rk3588" },
    { "id": "rock5b", "name": "Radxa Rock 5B", "soc": "rk3588" }
  ],
  "deviceDefaults": {
    "*": { "storage": "emmc" },
    "rk3588": { "loader": "boot/MiniLoaderAll.bin" }
  }
}
```

- GUI 主选择是 **厂商 → SoC 型号**（`socs`，带筛选）；`boards` 不显示，内部按 SoC 自动匹配。
- `socs[].bl=false` 显示 `· 需 BL`，表示暂无内置 BootLoader。
- 运行时 `soc` 是主参数；`board` 可选覆盖；`device` 是端口/块设备（`choice` 时由 `board`/`soc` 派生）。
- 合并顺序：用户参数 → `deviceDefaults[board]` → `deviceDefaults[soc]` → `deviceDefaults["*"]` → 字段 `default`。

`forms` 结构：

```json
{
  "id": "flash",
  "label": "Flash image",
  "fields": [
    { "name": "image", "label": "Image", "kind": "file", "required": true },
    { "name": "storage", "label": "Storage", "kind": "choice", "default": "emmc", "choices": ["emmc", "sd"] },
    { "name": "verify", "label": "Verify", "kind": "bool", "default": "true" },
    { "name": "note", "label": "Note", "kind": "text" }
  ]
}
```

- 字段 `kind`：`file` / `text` / `bool` / `choice`。
- 约定：名为 `image` 的字段作为 `FlashRequest.ImagePath`；其它字段进入 `Options` 字典（布尔转 `"true"/"false"`）。

## kind = process（JSON 行协议）

一次命令一个进程：主程序向 stdin 写一行 JSON，插件向 stdout 逐行写 JSON，处理完退出。

请求：

```json
{"cmd":"detect","options":{...}}
{"cmd":"flash","mode":"flash","image":"/path/img","options":{...}}
```

响应（每行一个 JSON）：

```json
{"log":"..."}
{"devices":[{"id":"0","name":"..."}]}
{"progress":{"percent":42,"message":"writing"}}
{"done":true}
{"sha256":"..."}
{"error":"..."}
```

- 非 JSON 行按普通日志处理。
- 主程序自动向 `options` 注入 `assets`（内置资源目录，含 `MiniLoaderAll.bin`）和 `pluginDir`。
- 非零退出或 `error` 视为失败。

示例（Rockchip 进程插件 `examples/plugins/rockchip/flasher.py`）：

```python
import json, sys, subprocess
req = json.loads(sys.stdin.readline())
opts = req.get("options") or {}
tool = opts.get("rkdeveloptool") or "rkdeveloptool"
def emit(o): sys.stdout.write(json.dumps(o)+"\n"); sys.stdout.flush()
emit({"log": "+ ld"})
# ... run tool, emit logs ...
emit({"done": True})
```

## kind = command（声明式命令模板）

manifest 直接声明命令，主程序逐步执行（每步一个进程）。适合包装现成 CLI 工具。

```json
{
  "id": "generic-bmaptool",
  "name": "bmaptool",
  "apiVersion": 1,
  "kind": "command",
  "modes": ["write"],
  "forms": [
    { "id": "write", "label": "copy to device", "fields": [
      { "name": "image", "label": "Image", "kind": "file", "required": true },
      { "name": "device", "label": "Device", "kind": "text", "required": true },
      { "name": "bmaptool", "label": "bmaptool", "kind": "text", "default": "bmaptool" }
    ]}
  ],
  "commands": {
    "write": [["{bmaptool}", "copy", "{image}", "{device}"]]
  }
}
```

占位符：

| 占位 | 值 |
|---|---|
| `{字段名}` | 表单/options 中该字段的值（允许 `.`、`-`、`_`） |
| `{image}` | `FlashRequest.ImagePath` |
| `{assets}` | 内置资源目录 |
| `{pluginDir}` | 插件目录 |

- 引用了未提供的占位符会报错并中止。
- 可选 `detect` 命令：`"commands": {"detect": [["tool","list"]]}`，其 stdout 每行作为一个设备项。

## 覆盖内置 provider

只要插件 `id` 与内置相同（如 `rockchip`），加载后用插件实现替换内置。示例 `examples/plugins/rockchip/` 即覆盖内置 Rockchip 流程，用于验证插件闭环。

## 新增一个厂商（步骤）

1. 新建目录 `plugins/<id>/`。
2. 写 `manifest.json`：`id` / `modes` / `forms`，纯 CLI 工具加 `kind:"command"` + `commands`；复杂流控用 `kind:"process"` + 脚本。
3. 验证：
   ```bash
   export ROBOOSIMAGER_PLUGINS=/path/to/plugins
   dotnet run -- --cli providers
   dotnet run -- --cli run --provider <id> --mode <mode> --image <img> --opt key=value
   ```
4. 需要真机时，接设备跑一次再标记“已验证”。

## 命令项与已知对应

厂商→工具→插件的完整表见 [README](../README.md#支持的平台--工具)。复杂工具（`pyamlboot`、`tegrarcm`、`spd_dump`、`snagboot`）用 `generic-command` 包装：设置 `tool` 与 `args`，`args` 中可用 `{image}`。

## 平台兼容

- 插件可声明 `platforms`；主程序只在与当前 OS 匹配时加载（不匹配会跳过并在 stderr 提示）。
- `--cli providers` 会显示 `[linux]` / `[linux,windows,macos]` 等。
- Python 进程插件：Windows 上 `python3` 常不存在，主程序会按 `python3 → python → py` 回退解释器。
- 命令插件：Windows 下裸程序名会补 `.exe` 从 PATH 解析；工具本身是否存在仍取决于安装。
- Linux-first 工具（bmaptool、flashrom、xfel、sunxi-fel、qdl、tegrarcm、spd_dump、snagboot）在 Windows 需自备工具或 WSL。

## 插件版本管理

- `version`：插件自身语义化版本；插件任何变更递增。
- `apiVersion`：与主机的协议/契约版本。仅当协议或 manifest 结构**不兼容**变更时才升；主机目前只接受 `1`。
- 同 `id` 覆盖内置；升级插件替换目录即可。`--cli providers` 会显示插件 `version`。
- 详见 [RELEASING.md](RELEASING.md)。

## 安全与许可

- 插件是可执行代码，只从受信任目录加载。
- 引入 GPL 工具（如 `rkdeveloptool`）时保持**独立进程调用**，不要链接其代码；随包分发需遵守 GPL。
