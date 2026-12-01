# tg-auto v2.0

轻量级 Telegram 自动化工具箱（Python 3.11+ / Telethon / systemd），适合 Debian 13 宿主机。与 tdl-bot 独立，不依赖青龙，不需要常驻进程。简单任务通过配置扩展，复杂交互通过 Python 模块扩展。

## 1. 功能与架构

- `token`：发送 /start，识别两级内联按钮，领取每日 Token，并验证已领取状态。
- `command`：发送一次配置中的命令（如 iKuuu 的 /checkin），按可配置关键词判断成功、已执行或失败，支持可选奖励提取。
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
│   ├── deploy.py          # 迁移与 systemd 配置同步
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

本机布局不变：

| 路径 | 用途 |
|---|---|
| ~/apps/tg-auto/ | 源码与 .venv |
| ~/.config/tg-auto/api_id、api_hash | Telegram 开发者应用凭据 |
| ~/.config/tg-auto/settings.env | 公共配置（TG_AUTO_PROXY） |
| ~/.config/tg-auto/tasks.toml | 所有任务定义、时间和启用状态 |
| ~/.local/state/tg-auto/tg_auto.session | 个人 Telegram 授权 |
| ~/.local/state/tg-auto/session.lock | 跨进程锁 |
| ~/.local/state/tg-auto/managed-timers.json | 管理的定时器实例清单 |
| ~/.local/state/tg-auto/legacy-units/ | v1 服务备份 |
| ~/.config/systemd/user/ | 模板及实例 timer drop-in |

凭据、Session 和真实本机配置不应提交 GitHub。配置与状态目录建议 700，文件 600。API ID/hash 不是 BotFather token。

## 2. 从 v1 升级（Debian 13）

先确认两个旧任务没有在执行，记录 timer 的启用状态。停止旧 timer **但不要 disable**，以便迁移读取其状态。

```bash
cd ~/apps/tg-auto
systemctl --user is-enabled tg-auto.timer tg-auto-command.timer
systemctl --user stop tg-auto.timer tg-auto-command.timer
systemctl --user is-active tg-auto.service tg-auto-command.service
# 确认 service 均不在执行后：
git pull --ff-only
bash scripts/install.sh
```

安装器会：

1. 保留现有 API 凭据、settings.env、Session 和虚拟环境。
2. 如果 tasks.toml 不存在，读取旧环境变量中的 Bot/命令，读取旧 timer 启用状态及简单的每日时间和随机延迟，生成 token、ikuuu 任务。
3. 安装两个模板，生成 per-instance timer drop-in。
4. 停止、禁用并备份旧 service/timer，再启用原本启用的任务实例。复杂的自定义旧定时表达式不会静默覆盖，需要手工配置 tasks.toml。
5. 以后以 tasks.toml 的 enabled 为准。旧环境变量保留用于迁移记录，不再作为任务配置来源。

如果迁移失败，先阅读报错及本机 tasks.toml，不要删除 Session 或盲目重跑签到。首次启用持久化 timer 可能发生补执行；已执行状态由 Bot 回复验证。

```bash
cat ~/.config/tg-auto/tasks.toml
.venv/bin/python -m tg_auto.runner --list
systemctl --user list-timers --all 'tg-auto*'
systemctl --user start tg-auto@token.service
journalctl --user -u tg-auto@token.service -n 30 --no-pager
systemctl --user start tg-auto@ikuuu.service
journalctl --user -u tg-auto@ikuuu.service -n 30 --no-pager
```

回退 v1：先用 v2 的普通卸载停止并移除新实例（保留凭据、配置和源码），再切回原 commit `d75e04c`，运行旧安装脚本，并按迁移前记录重新启用旧 timer。原始 unit 备份在 legacy-units 中；自定义配置需核对后恢复。

## 3. 首次安装

```bash
sudo apt update
sudo apt install -y git python3 python3-venv
mkdir -p ~/apps
git clone https://github.com/Jankinsu/tg-auto.git ~/apps/tg-auto
cd ~/apps/tg-auto
bash scripts/install.sh
```

使用普通用户，不要 sudo bash。首次按提示输入 API ID/hash 并授权 Telegram。若缺少 Debian venv 组件，可安装 python3.13-venv。首次安装默认无已启用的任务。安装后编辑 ~/.config/tg-auto/settings.env（代理可留空），并配置 tasks.toml；可参考 config/tasks.toml.example。

```bash
nano ~/.config/tg-auto/settings.env
nano ~/.config/tg-auto/tasks.toml
bash scripts/sync-tasks.sh
```

## 4. 任务配置与扩展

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

## 5. 运行、日志、维护工具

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

旧的 login.py、inspect_buttons.py、checkin.py、command_checkin.py 保留为兼容命令入口，v2 定时服务不再使用它们。首次迁移前须停止旧 timer，以免旧 service 的外层 flock 与 v2 客户端内部锁重复获取。

如需退出 SSH 后仍运行：

```bash
loginctl show-user "$USER" -p Linger
sudo loginctl enable-linger "$USER"
```

linger 是用户全局设置，卸载不会自动关闭。

## 6. 更新和卸载

常规更新：

```bash
cd ~/apps/tg-auto
git pull --ff-only
bash scripts/install.sh
```

修改任务配置后只需 bash scripts/sync-tasks.sh。模板变更需要重新安装。安装器不覆盖已有本机配置；启用状态以 tasks.toml 为准。

普通卸载（保留代码、凭据、配置、Session）：

```bash
bash scripts/uninstall.sh
```

彻底卸载（删除本机代码、配置及 Session，需要确认）：

```bash
bash scripts/uninstall.sh --purge
```

删除 Session 不等于在 Telegram 服务端撤销授权；必要时在 Telegram 的 Settings → Devices 中终止会话。卸载不影响 tdl-bot、Throne、青龙、系统 Python、linger、GitHub 和 journal 历史。

## 7. 测试

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q tg_auto tools
bash -n scripts/install.sh scripts/sync-tasks.sh scripts/uninstall.sh
```

GitHub Actions 在 Python 3.11/3.13 上执行测试。单元测试不连接真实 Telegram，不需要凭据，不发送真实签到命令；实际代理、账号和 timer 迁移仍需在 Debian 环境验收。
