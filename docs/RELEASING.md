# 版本与发布

## 应用版本

- 语义化版本 `MAJOR.MINOR.PATCH`，例如 `0.1.0`。
- 唯一来源：`RoboOSImager.csproj` 的 `<Version>`。
- 查看：`roboparty-imager --version` 或 `--cli version`。

| 变更 | 升级位 |
|---|---|
| 破坏性 CLI/插件契约变更 | MAJOR |
| 新增功能（向后兼容） | MINOR |
| 修复 | PATCH |

发布时版本号与 tag 一致：`<Version>` = `0.1.0` → tag `v0.1.0`。

## CI

`.github/workflows/ci.yml`：push 到 `main` 和 PR 时，在 **ubuntu-latest + windows-latest** 上 `dotnet build -c Release` 并跑 `dotnet test`。

## Release / Tag

`.github/workflows/release.yml`：push tag `v*` 时：

1. 两个平台跑测试；
2. `dotnet publish -c Release -r <rid> --self-contained true`；
3. 打包 `roboparty-imager-linux-x64.tar.gz` / `roboparty-imager-win-x64.zip`；
4. 创建 GitHub Release，附带两个包和自动生成说明。

发布步骤：

```bash
# 1. 改版本号（RoboOSImager.csproj 的 <Version>）
# 2. 提交
git commit -am "chore: release v0.1.1"
# 3. 打 tag 并推送（触发 Release）
git tag v0.1.1
git push origin main --tags
```

> 注意：tag 与 `<Version>` 必须一致；Windows 包内置 `app.manifest`（requireAdministrator）。

## 插件版本管理

插件 manifest 有两个版本字段：

| 字段 | 含义 | 何时改 |
|---|---|---|
| `version` | 插件自身语义化版本（`0.1.0`） | 插件任何功能/命令/表单变更 |
| `apiVersion` | 与主机的协议/契约版本（当前 `1`） | 仅当插件协议或 manifest 结构**不兼容**变更 |

规则：

- 主机只加载 `apiVersion == 1` 的插件，不匹配会跳过（stderr 提示）。
- 插件 `version` 独立于应用版本，可各自演进。
- `forms` / `commands` / 协议字段的**破坏性**改动才升 `apiVersion`；只加新字段/新模式升 `version` 即可。
- 同 `id` 插件覆盖内置 provider；升级插件只需替换其目录。

查看当前加载的插件与版本：

```bash
roboparty-imager --cli providers
```

## 发布前检查清单

- [ ] `dotnet build -c Release` 通过
- [ ] `dotnet test tests/RoboOSImager.Tests` 通过
- [ ] `--cli providers` 列表符合预期（含插件版本）
- [ ] 真机验证涉及的 provider（当前至少 Rockchip）
- [ ] `RoboOSImager.csproj` 的 `<Version>` 与 tag 一致
