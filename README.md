# 🤖 tg-auto

[![Tests](https://github.com/Jankinsu/tg-auto/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Jankinsu/tg-auto/actions/workflows/tests.yml) [![Release](https://img.shields.io/github/v/release/Jankinsu/tg-auto)](https://github.com/Jankinsu/tg-auto/releases/latest) ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![Platform](https://img.shields.io/badge/Platform-Debian%2013-A81D33)

轻量级、配置驱动的 Telegram 自动化工具箱（Python 3.11+ / Telethon / systemd），适合 Debian 13 宿主机。当前实现聚焦个人 Telegram 账号与 Bot 的每日定时交互；与 tdl-bot 独立，不依赖青龙，不需要常驻进程。

**设计理念：简单任务通过配置扩展，复杂任务通过模块扩展，公共基础设施只维护一份。**

## 1. 🎯 支持的任务类型与能力边界

| 类型 | 交互方式 | 扩展方式 |
|---|---|---|
| `command` | 发送单条 Slash 命令，接收回复并按关键词判断成功、已执行或失败；可选奖励提取 | 同类 Bot 只需新增配置 |
| `token` | 发送 `/start`，识别特定两级内联按钮，领取每日 Token 并验证状态 | 专用模块，仅适用于符合现有菜单规则的 Bot |

### Token 任务执行流程

```mermaid
flowchart TD
    A["发送 /start"] --> B["识别一级菜单唯一入口"]
    B --> C{"入口可识别？"}
    C -- 否 --> F["报错退出"]
    C -- 是 --> D["点击入口，确认二级菜单"]
    D --> E{"领取状态"}
    E -- 已领取 --> G["正常退出"]
    E -- 未知 --> F
    E -- 可领取 --> H{"预览模式？"}
    H -- 是 --> I["结束预览，不领取"]
    H -- 否 --> J["点击每日领取按钮"]
    J --> K{"验证已领取状态"}
    K -- 成功 --> L["记录成功"]
    K -- 超时 --> F
```

一级菜单兼容旧入口 `点击领取余额` 和动态入口（如 `🎁 领每日 500 万`）。匹配时忽略首尾装饰符号，兼容数字及空格变化，并要求核心文本完整匹配、入口唯一。二级菜单仍按专用规则识别，领取后必须验证状态。

任务类型由 Python 模块定义；任务实例由 `tasks.toml` 中的独立配置段定义，指定 Bot、参数、每日执行时间和启用状态。同一类型可配置多个实例。

当前仅实现每日定时 Bot 交互，不支持任意多步骤流程编排、常驻消息监听、频道或群组自动化、多账号管理或复杂调度。项目长期定位仍是 Telegram 自动化工具箱；其他场景在实际需求出现后再扩展，不代表当前已支持。

## 2. 🏗️ 架构与文件布局

### 系统架构

```mermaid
flowchart TD
    A["tasks.toml"] --> B["配置同步 deploy"]
    B --> C["systemd 实例 timer / service"]
    C --> D["Runner"]
    A --> D
    D --> E["共享 Telegram 客户端"]
    E --> F["解析目标 Bot"]
    F --> G{"任务类型"}
    G --> H["command 模块"]
    G --> I["token 模块"]
    H --> J["Telegram Bot"]
    I --> J
    E --- K["代理 / Session / 互斥锁"]
    H --> L["TaskResult / journal"]
    I --> L
```

- 共享个人 Telegram MTProto Session、代理、配置、客户端生命周期、互斥锁及任务结果。
- 每个任务使用 systemd 实例化 service/timer，独立日志和调度。
- 配置了代理时，如果缺少代理依赖，直接报错，不静默直连。

```text
tg-auto/
├── tg_auto/
│   ├── config.py          # 公共凭据与代理配置
│   ├── task_config.py     # TOML 校验
│   ├── proxy.py
│   ├── session.py         # 统一 Session 锁
│   ├── client.py
│   ├── result.py
│   ├── runner.py          # 任务入口及类型注册
│   ├── deploy.py          # systemd 配置同步
│   └── tasks/
│       ├── token.py
│       └── command.py
├── tools/                 # 登录和只读按钮探测
├── config/                # 配置示例
├── systemd/               # 实例模板
├── scripts/               # 安装、同步、卸载
├── tests/
└── README.md
```

本机布局：

| 路径 | 用途 |
|---|---|
| ~/apps/tg-auto/ | 源码与 .venv |
| ~/.config/tg-auto/api_id、api_hash | Telegram 开发者应用凭据 |
| ~/.config/tg-auto/settings.env | 公共配置（TG_AUTO_PROXY） |
| ~/.config/tg-auto/tasks.toml | 所有任务定义、时间和启用状态 |
| ~/.local/state/tg-auto/tg_auto.session | 个人 Telegram 授权 |
| ~/.local/state/tg-auto/session.lock | 跨进程锁 |
| ~/.local/state/tg-auto/managed-timers.json | 管理的定时器实例清单 |
| ~/.config/systemd/user/ | 模板及实例 timer drop-in |

凭据、Session 和真实本机配置不应提交 GitHub。配置与状态目录建议 700，文件 600。API ID/hash 不是 BotFather token。

## 3. 🚀 安装部署

```bash
sudo apt update
sudo apt install -y git python3 python3-venv
mkdir -p ~/apps
git clone https://github.com/Jankinsu/tg-auto.git ~/apps/tg-auto
cd ~/apps/tg-auto
bash scripts/install.sh
```

使用普通用户，不要 sudo bash。首次按提示输入 API ID/hash 并授权 Telegram。若缺少 Debian venv 组件，可安装 python3.13-venv。首次安装创建空的 `[tasks]` 配置，默认没有已启用的任务。安装后编辑 ~/.config/tg-auto/settings.env（代理可留空），并配置 tasks.toml；可参考 config/tasks.toml.example。

```bash
nano ~/.config/tg-auto/settings.env
nano ~/.config/tg-auto/tasks.toml
bash scripts/sync-tasks.sh
```

## 4. ⚙️ 任务配置与扩展

```toml
[tasks.token]
type = "token"
bot = "@your_token_bot"
enabled = true
schedule = "09:10"
random_delay_seconds = 300

[tasks.ikuuu]
type = "command"
bot = "@iKuuuu_VPN_bot"
enabled = true
schedule = "09:20"
random_delay_seconds = 300
command = "/checkin"
success_keywords = ["成功"]
already_keywords = ["签到过", "签过到"]
failure_keywords = ["未签到过", "没有签到过", "没签到过", "未签过到", "没有签过到", "没签过到", "未成功", "不成功", "没有成功", "没成功", "尚未成功"]
reward_pattern = '(\d+(?:\.\d+)?\s*MB)'
reply_timeout = 20
```

- task ID 使用小写字母开头，允许小写字母、数字、下划线及连字符，最长 48 字符。
- schedule 为每日 HH:MM，使用 Debian 本地时区；random_delay_seconds 默认 300。
- enabled 控制定时器，不限制手动执行。每次修改配置后运行同步脚本。
- command 只允许一个 slash 命令；failure_keywords 优先，其次 already_keywords，最后 success_keywords。所有匹配为区分大小写的子串匹配。
- reward_pattern 可省略；如果提供必须至少一个捕获组，第一组为日志奖励信息，匹配不到也不影响成功状态。
- 未知或失败回复记录原文并以非零状态退出，不自动重复发送。回复可能包含敏感信息，应谨慎分享 journal。
- token 类型保持原有专用两级菜单识别逻辑，不是任意按钮流程引擎。

新增命令任务只需追加配置，例如：

```toml
[tasks.another]
type = "command"
bot = "@another_bot"
enabled = false
schedule = "09:30"
command = "/sign"
success_keywords = ["success", "成功"]
already_keywords = ["already", "已签到"]
failure_keywords = ["failed", "失败", "未成功"]
```

```bash
bash scripts/sync-tasks.sh
systemctl --user start tg-auto@another.service
journalctl --user -u tg-auto@another.service -n 20 --no-pager
# 验证后编辑 tasks.toml，设置 enabled = true，再同步。
bash scripts/sync-tasks.sh
```

删除任务配置并同步会停止、禁用其 timer/service，并清理本项目生成的 drop-in。停用任务请设置 enabled = false 并同步，而非只手工 disable（下次同步会按配置恢复）。

新增复杂类型：实现 tg_auto/tasks/ 下的 async run(client, entity, task, *, preview=False)，返回 TaskResult；在 task_config.py 校验其配置并在 runner.py 注册类型，添加测试。不要在业务模块自行创建 Session 或客户端。

## 5. 🔍 运行、日志、维护工具

```bash
# 查看任务
.venv/bin/python -m tg_auto.runner --list
# 手动运行
systemctl --user start tg-auto@ikuuu.service
# 不经过 systemd 也可执行（仍使用统一 Session 锁）
.venv/bin/python -m tg_auto.runner ikuuu
# 预览：token 仅导航，不领取；command 不发送命令
.venv/bin/python -m tg_auto.runner token --preview
# 授权和只读探测
.venv/bin/python -m tools.login
.venv/bin/python -m tools.inspect_buttons --task token
# 查看日志
journalctl --user -u tg-auto@ikuuu.service -n 50 --no-pager
```

如需退出 SSH 后仍运行：

```bash
loginctl show-user "$USER" -p Linger
sudo loginctl enable-linger "$USER"
```

linger 是用户全局设置，卸载不会自动关闭。

## 6. 📦 更新和卸载

仅更新业务代码或 README（例如本次菜单兼容性修复），无需重新安装：

```bash
cd ~/apps/tg-auto
git pull --ff-only
```

依赖或 systemd 模板发生变化时，执行完整更新：

```bash
cd ~/apps/tg-auto
git pull --ff-only
bash scripts/install.sh
```

修改任务配置后只需 bash scripts/sync-tasks.sh。

正式发布版本不再提供早期开发版的自动迁移及旧命令入口。尚未迁移的早期开发版用户需先按历史版本的迁移说明完成升级（[迁移版本 README](https://github.com/Jankinsu/tg-auto/blob/4347ce7b3a0ea98932ab183831d38b94b1bf5f5f/README.md)）。已完成配置驱动架构迁移的用户可按下方一次性清理说明去除本机遗留配置。模板变更需要重新安装。安装器不覆盖已有本机配置；启用状态以 tasks.toml 为准。

普通卸载（保留代码、凭据、配置、Session）：

```bash
bash scripts/uninstall.sh
```

彻底卸载（删除本机代码、配置及 Session，需要确认）：

```bash
bash scripts/uninstall.sh --purge
```

删除 Session 不等于在 Telegram 服务端撤销授权；必要时在 Telegram 的 Settings → Devices 中终止会话。卸载不影响 tdl-bot、Throne、青龙、系统 Python、linger、GitHub 和 journal 历史。

## 7. 🧪 测试

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q tg_auto tools
for script in scripts/*.sh; do bash -n "$script"; done
```

GitHub Actions 在 Python 3.11/3.13 上执行测试。单元测试不连接真实 Telegram，不需要凭据，不发送真实签到命令；实际代理、账号和 timer 运行仍需在 Debian 环境验收。

## 8. 🧹 已迁移用户的一次性清理

在确认新版任务运行正常、旧的四个 service/timer 已不再使用后，运行 `bash scripts/cleanup-legacy.sh` 预览清理范围。确认无误后执行 `bash scripts/cleanup-legacy.sh --apply`。脚本只删除已迁移的三个旧任务变量及明确命名的旧 unit 备份；保留 `tasks.toml`、代理、凭据、Session、互斥锁、实例 timer 和日志。若仍检测到旧服务文件或启用状态，脚本拒绝清理；应先完成历史版本的迁移。清理会移除旧备份，若仍需回退请事先另行安全备份。
