<p align="center">
  <img src="assets/logo.svg" width="96" height="96" alt="Sidebar Sync Logo" />
</p>

<h1 align="center">Antigravity Sidebar Sync（侧边栏追问自动回流）</h1>

<p align="center">
  <strong>彻底解决 Antigravity 侧边栏划词追问（<code>@[Quote]</code>）切回主对话后“失忆”的问题。</strong>
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#安装方式">安装方式</a> ·
  <a href="#工作原理">工作原理</a> ·
  <a href="#自定义配置">自定义配置</a> ·
  <a href="#隐私与性能">隐私与性能</a>
</p>

---

## 为什么做这个插件？

在 **Google Antigravity** 中，当你划词在右侧边栏展开追问（`@[Quote]`）时，底层会单向分叉出一个独立的临时子会话：

- **主对话 → 侧边栏**：打通（侧边栏能看到主对话历史）。
- **侧边栏 → 主对话**：完全隔离（切回主对话继续聊，主对话根本不知道你刚才在侧边栏问了什么、讨论出什么结论）。

**Antigravity Sidebar Sync** 基于 Antigravity 原生 `Stop` + `PreInvocation` 生命周期 Hook，在你切回主对话发下一句话时，自动把未同步的侧边栏问答无感注入主对话上下文——告别手动复制粘贴。

## 核心特性

- **无感自动回流**：在侧边栏随便展开追问多少轮，切回主对话直接接着聊即可。
- **100% 纯本地运行**：仅使用 Python 标准库（`Python 3.10+`），零第三方依赖、零联网、不上传任何数据。
- **闲时零开销**：没有新的侧边栏追问时，Hook 毫秒级跳过，**多花 0 个 token**。
- **多项目严格隔离**：按工作区路径与父会话步数精准匹配，不同项目绝不串台，也不会被子代理（Subagent）误消费。
- **防重复、可配置**：每条侧边栏追问只同步一次；默认全文原样回流，也支持切换摘要截断模式或仅同步问题模式，自动适配中英文。

## 工作原理

```text
  [侧边栏划词追问（@[Quote]）]
                │
                │  侧边栏回答完成 → 触发 Stop Hook
                ▼
     自动提取「引用片段 + 提问 + 完整回答」
     按工作区写入本地轻量队列
                │
                │  切回主对话发送下一条消息
                │  → 触发 PreInvocation Hook（仅 invocationNum == 0）
                ▼
     自动注入未同步的侧边栏问答到主对话上下文
     并标记为已同步（绝不重复注入）
```

## 安装方式

### Windows（PowerShell）

```powershell
git clone https://github.com/leezhuo743-pixel/antigravity-sidebar-sync.git
cd antigravity-sidebar-sync
.\install.ps1
```

*（如果电脑没装 Git：直接点击页面右上角 **Code → Download ZIP** 下载解压，在文件夹内打开 PowerShell 运行 `.\install.ps1` 即可。）*

### macOS / Linux

```bash
git clone https://github.com/leezhuo743-pixel/antigravity-sidebar-sync.git
cd antigravity-sidebar-sync
chmod +x install.sh
./install.sh
```

安装脚本会自动检测本机 Python 路径并写入 `~/.gemini/config/plugins/sidebar-sync`，Antigravity 会自动发现并启用插件，**无需重启**。

### 验证是否生效

```bash
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --doctor
```

实测方式：在主对话中随便划选几个字 → 侧边栏追问一句等答完 → 切回主对话直接问 **“我刚才在侧边栏问了什么？”**。

## 自定义配置

零配置开箱即用。如需调整行为，可将 `config.example.json` 复制为 `~/.gemini/config/plugins/sidebar-sync/config.json`：

| 配置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `sync_mode` | `"full"` | `"full"`（全文原样回流）、`"summary"`（按字数截断）或 `"question_only"`（仅同步引用与提问） |
| `max_answer_chars` | `0` | 单条回答字数上限（`full` 模式下 `0` 为不截断；`summary` 模式下默认 `800`） |
| `max_total_inject_chars` | `40000` | 单批次多条合并总字数保护上限（最新一条始终完整保留） |
| `max_items_per_sync` | `10` | 单次回流最多包含的侧边栏追问条数 |
| `max_age_hours` | `24` | 超过该小时数的历史未读侧边栏追问不再自动注入 |
| `show_badge` | `true` | 是否在主对话回复开头显示一行 `🔗 已自动同步 N 条侧边栏追问` 提示 |
| `language` | `"auto"` | `"auto"`（自动识别中英文）、`"zh"` 或 `"en"` |

## 常用命令行工具

```bash
# 自检运行环境、配置与近期同步记录
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --doctor

# 清空本地待同步队列
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --clear
```

## 卸载方式

- **Windows**：运行 `.\uninstall.ps1`
- **macOS / Linux**：运行 `./uninstall.sh`
- 也可随时在 Antigravity 的 **插件管理页（Customizations）** 中一键禁用。

## 隐私与性能

- 仅读取 Antigravity Hook 传入的本地 `transcript.jsonl`，不访问网络、不调用任何外部 API。
- 本地队列数据存放在 Antigravity 插件数据目录（`PLUGIN_DATA`）中，自动清理超过 7 天的旧记录。
- 任何异常均采用安全降级（fail-open 返回 `{}`），绝不卡死或打断正常对话。

## 运行测试

```bash
python -m unittest discover -s tests -v
```

## 开源协议

[MIT](LICENSE) © 2026 [Oymmm](https://github.com/leezhuo743-pixel)
