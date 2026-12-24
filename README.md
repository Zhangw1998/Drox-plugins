# Drox-plugins

[Drox](https://github.com/Zhangw1998/Drox) 专用抓包与动态 Hook 独立插件仓库（**mitmproxy 12.x** + **Frida 17.x**）。

本仓库不提交任何二进制到 Git 历史，所有三端压缩包与 `plugins-manifest.json` 均由 GitHub Actions 自动拉取官方产物、打包、冒烟校验并发布至 GitHub Releases。

## 发布产物一览

每次触发 `Build Drox Plugins` 工作流后，自动生成以下 Release 资产：

- `plugins-manifest.json`：版本清单、适配范围、各平台文件大小与 SHA-256 校验值（Drox 启动/下载时自动拉取）
- **单组件包**（供 Drox 内按需一键下载）：
  - `drox-mitmproxy-{macos-arm64,linux-x86_64}.tar.gz` / `drox-mitmproxy-windows-x86_64.zip`
  - `drox-frida-{macos-arm64,linux-x86_64}.tar.gz` / `drox-frida-windows-x86_64.zip`（内含绿色便携 Python 3.12 + `frida 17.x` + `frida-tools 14.x` + 预编译官方 `frida-java-bridge`，零系统依赖）
- **二合一离线合包**（方便在 GitHub 网页手动下载一次直接拖入 Drox 窗口同时安装两者）：
  - `drox-plugins-{macos-arm64,linux-x86_64}.tar.gz` / `drox-plugins-windows-x86_64.zip`
- **手机端配套 `frida-server`**：
  - `frida-server-<ver>-android-{arm64,arm,x86_64}.xz`（与宿主机 Frida 17 版本 100% 对齐）

## 首次建仓与发版步骤

```bash
# 1. 将本目录初始化为独立仓库并推送至 GitHub（请先在 GitHub 创建空仓库 Zhangw1998/Drox-plugins）
cd tool/drox-plugins
git init -b main
git add .
git commit -m "chore: init Drox-plugins automated build workflow"
git remote add origin https://github.com/Zhangw1998/Drox-plugins.git
git push -u origin main
```

2. 打开 GitHub 仓库 → **Actions** → 选择 **Build Drox Plugins** → 点击 **Run workflow**：
   - 所有版本号参数均支持留空（自动解析对应大版本的最新稳定版）或手动指定；
   - 等待约 3–5 分钟，工作流会自动创建一个新的 GitHub Release 并设为 `Latest`。
3. 回到 Drox 桌面端，在「网络抓包」或「动态 Hook」页直接点击 **一键下载安装** 即可！
