# Mellow 中枢

Python 3.11+、FastAPI、逐记录加密 SQLite，单实例运行。协议 `/api/preview`，网页管理台在 `/console`，随服务一起启动，不需要单独的前端构建。

```sh
python3 -m venv services/center/.venv
services/center/.venv/bin/python -m pip install -e 'services/center[dev]'
services/center/.venv/bin/python -m pytest services/center/tests -q
services/center/.venv/bin/mellow-center --help
```

部署、配对、证书、备份和升级见[部署中枢](../../docs/部署中枢.md)，管理台的用法见[使用指南](../../docs/使用指南.md#网页管理台)。模型密钥、资料库、备份和 TLS 私钥不进入 Git。

源码里先看 `domain.py`（同步操作的验证与执行）、`life_system.py`（上下文与人生关系）、`retrieval.py`（检索）、`proactive.py`（主动建议）和 `cli.py`（命令行入口）。

其他常看的文件：

- `downloads.py`：`/downloads/` 下载页、`manifest.json` 和 `android/latest.apk`，鉴权为局域网或 Tailscale 地址段、设备令牌或管理员 Cookie。
- `sync_policy.py`：移动网络或非局域网手机的轻量快照，跳过大文件类记录，单条记录不超过 64KB。
- `space_migration.py`：把旧的 `life` / `work` 空间归并到 `personal`，见[个人资料合并迁移](../../docs/个人资料合并迁移.md)。
- `embeddings.py`：语义模型的固定版本和 SHA-256、带重试的下载，`MELLOW_MODEL_MIRROR=hf-mirror.com` 时优先走国内镜像。

可选依赖：`dev`（测试）、`browser`（浏览器验收）和 `voice`（`faster-whisper`，中枢侧语音转写），例如 `pip install -e 'services/center[voice]'`。

浏览器验收：安装 `services/center[dev,browser]`，执行 `./scripts/dev/local-env.sh console`，用本机 Chrome 和独立合成库，报告与截图保存在 `dist/local-build/console` 和 `dist/local-build/admin`。其他平台用 `MELLOW_CHROME` 指定 Chromium 路径。
