# 架构说明

## 总览

```
        ┌──────────────┐        ┌──────────────┐
        │  MainWindow  │        │     Cli      │
        │  (Avalonia)  │        │  (--cli ...) │
        └──────┬───────┘        └──────┬───────┘
               └────────────┬──────────┘
                     ┌───────▼────────┐
                     │ ProviderRegistry│
                     └───────┬────────┘
        ┌────────────────────┼─────────────────────┐
        │                    │                     │
 ┌──────▼──────┐   ┌─────────▼────────┐   ┌────────▼─────────┐
 │ Rockchip    │   │ SdImageWriter    │   │ PluginLoader     │
 │ (built-in)  │   │ (built-in)       │   │ → Process/Command │
 └──────┬──────┘   └─────────┬────────┘   └────────┬─────────┘
        │                    │                     │
 ┌──────▼──────┐   ┌─────────▼────────┐   ┌────────▼─────────┐
 │RkFlashService│  │DiskImageWriter   │   │ 外部插件（进程） │
 │ (rkdevtool) │   │ (Linux/Windows)  │   │ 外部 CLI（command）│
 └─────────────┘   └──────────────────┘   └──────────────────┘
```

- **UI/CLI 都只依赖 `ProviderRegistry`**，不直接依赖具体厂商。
- `ProviderRegistry.CreateDefault()`：先注册内置 provider，再用 `PluginLoader.Discover()` 合并外部插件；同 `id` 覆盖内置。

## 关键抽象

- `IFlashProvider`：`Id` / `DisplayName` / `Modes` / `Forms` / `DetectAsync` / `FlashAsync`。
- `FlashRequest(Mode, ImagePath, Options)`：所有输入统一为“一个镜像路径 + 选项字典”。
- `FieldSpec` / `ModeSpec`：GUI 表单元数据（file/text/bool/choice）。

## 内置 provider

- `RockchipFlashProvider`：调用 `RkFlashService`，流程 `ld → db → cs → wl 0 → rd`，以及 `erase-qspi`（`cs 9 → ef`）。
- `SdImageWriterProvider`：调用 `DiskImageWriter` 写块设备，可选回读校验；Linux 下可枚举 `/sys/block`。

## 插件适配

- `ProcessFlashProvider`：启动外部可执行，按 JSON 行协议通信；一行命令一个进程，崩溃隔离、语言无关。
- `CommandFlashProvider`：从 `manifest.commands` 逐步执行 argv，支持 `{字段}` / `{image}` / `{assets}` / `{pluginDir}` 占位；适合包装现成 CLI。

## 写盘路径

- **Linux**：`FileStream` 写 `/dev/sdX`，`Flush(true)` 落盘；回读校验。
- **Windows**：`WindowsRawDisk` 用 `CreateFileW` 打开 `\\.\PhysicalDriveN`，`FSCTL_LOCK_VOLUME`/`FSCTL_DISMOUNT_VOLUME` 卸载卷，按扇区对齐写，`FlushFileBuffers`，回读校验。UAC 由 `app.manifest`（`requireAdministrator`）保证。

## 图像输入

`ImageStreams.Open` 按扩展名解压：`.xz`（SharpCompress）、`.gz`/`.zip`（内置），`.zst` 暂不支持。写盘同时计算 SHA256；`verify` 时回读比对。

## 扩展点

- 加厂商：新增 `plugins/<id>/manifest.json`（`command`）或脚本（`process`），无需改代码。
- 改造 UI：GUI 依据 `Forms` 自动渲染，新 provider 自动出现页签/表单。
- 加内置：实现 `IFlashProvider` 后加入 `ProviderRegistry.CreateDefault()`。

## 测试

`tests/RoboOSImager.Tests`（xUnit）覆盖：表单解析、插件发现/跳过、命令占位符替换与执行、gzip 写盘 + 校验。与 UI 解耦，无需硬件。
