# GitHub 与网页搜索优化说明

本文说明如何让其他人通过 GitHub 搜索、Bing、Google、百度等网页搜索找到本仓库。仓库内能做的内容优化已经完成；GitHub 仓库的 About 描述、Topics 和 Pages 需要在推送到 GitHub 后在网页端设置一次。

## 1. 仓库内已完成的优化

- `README.md`：包含项目中文名称、英文名称、阴阳师/阴阳师辅助工具等相关关键词、功能说明、下载链接、常见问题和英文简介。
- `app/index.html`：包含标题、description、keywords、Open Graph、Twitter Card、JSON-LD 结构化数据与 `noscript` 说明。
- `app/src/App.vue`：浏览器端桌面版提示包含阴阳师辅助工具、御魂评分、式神图鉴、阵容助手、模拟器直读等说明。
- `app/package.json`、`app/src-tauri/Cargo.toml`、`app/src-tauri/tauri.conf.json`：补充项目描述、关键词与安装包说明。
- `docs/index.html`：独立静态落地页，开启 GitHub Pages 后可直接用于网页搜索收录。

## 2. 推送到 GitHub 后必须设置的仓库信息

请将仓库设为 **Public**，否则搜索引擎无法收录。

### 推荐仓库名

优先使用带关键词的全小写英文名称：

- `yinyangdai-workbench`
- 或 `yinyangdai`

如果仓库已经创建并使用了其他名称，可以在 GitHub 仓库 Settings 中重命名；旧地址会自动跳转。

### About 描述（复制到仓库右侧 About 编辑框）

```text
阴阳师辅助工具｜阴阳代工作台：本地 Windows 桌面版，支持御魂评分、式神图鉴、阵容助手、MuMu / 雷电模拟器直读。
```

### Topics（仓库主题，最多 20 个）

逐个添加或按逗号分隔粘贴：

```text
onmyoji, onmyoji-helper, onmyoji-tool, onmyoji-desktop, yinyangshi, yinyangdai, tauri, vue3, typescript, rust, fastapi, python, windows-desktop, mumu-emulator, ldplayer, game-tool, soul-analyzer, shikigami, local-first
```

### Website（可选）

开启 GitHub Pages 后，把 Pages 地址填入 About 的 Website：

```text
https://<你的GitHub用户名>.github.io/<仓库名>/
```

## 3. 开启 GitHub Pages 落地页

仓库已提供 `docs/index.html`，启用后会通过 `https://<用户名>.github.io/<仓库名>/` 访问，页面中的“GitHub 仓库”按钮会自动指向当前仓库。

操作步骤：

1. 将仓库推送到 GitHub 并设为 Public。
2. 打开仓库 **Settings → Pages**。
3. **Build and deployment → Source** 选择 **Deploy from a branch**。
4. Branch 选择 `master`（或 `main`），目录选择 `/docs`，保存。
5. 等待 Pages 构建完成，打开返回的网址确认可访问。

## 4. 推送到 GitHub

当前本地仓库还没有配置 `origin`。创建公开仓库后可以执行：

```powershell
git remote add origin https://github.com/daydaygoupdayday/<仓库名>.git
git push -u origin master
```

如果默认分支使用 `main`，请按实际分支名调整。推送后在仓库首页确认：

- README 正常显示中文标题、徽章、下载链接和 FAQ；
- About 描述与 Topics 已填写；
- License 被识别为 MIT；
- 仓库可见性为 Public。

## 5. 提交给搜索引擎

### GitHub 搜索

GitHub 站内搜索主要依赖仓库名、About 描述、Topics 和 README 文本；完成以上设置后，可以直接验证：

```text
阴阳师辅助工具
阴阳代工作台
onmyoji-helper
```

### Bing / Google

- 公开 GitHub 仓库页通常会被自然发现和收录。
- 由于 `github.com/<用户>/<仓库>` 是 GitHub 子路径，无法单独在 Search Console 验证该子路径；可通过 GitHub Pages 落地页提交。
- 开启 Pages 后，在 Google Search Console / Bing Webmaster Tools 添加 URL 前缀：
  `https://<用户名>.github.io/<仓库名>/`
- 按平台给出的 HTML 标签验证方式，在 `docs/index.html` 的 `<head>` 中临时加入验证标签并推送，完成验证后使用“网址检查 / URL 检查”请求编入索引。
- 也可以在 GitHub 个人主页 README 或相关公开页面添加本项目链接，帮助搜索引擎发现仓库。

### 百度

- 百度对 GitHub 原始页面收录可能较慢；建议同时使用 GitHub Pages 落地页，并在百度搜索资源平台提交 Pages 网址。
- 保持内容真实、可读，不需要堆砌关键词，也不要购买垃圾外链。

## 6. 验证与预期

可以用以下方式搜索验证：

```text
"阴阳代工作台"
"阴阳师辅助工具" 阴阳代
site:github.com daydaygoupdayday 阴阳师
```

搜索引擎收录通常需要数天到数周，且排名受仓库活跃度、外部链接、页面内容质量等因素影响；以上配置是提高可发现性的基础优化，不保证固定排名。
