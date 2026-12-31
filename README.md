# JM视频解析

[![自动测试](https://github.com/yizhilks/JMVideo/actions/workflows/test.yml/badge.svg)](https://github.com/yizhilks/JMVideo/actions/workflows/test.yml)
[![发布版本](https://img.shields.io/github/v/release/yizhilks/JMVideo)](https://github.com/yizhilks/JMVideo/releases/latest)

在自己的电脑或服务器上解析哔哩哔哩和抖音的公开视频。粘贴分享文字或作品链接，选择视频或封面，确认后保存文件。支持手机和电脑浏览器，打开页面即可使用。

**[下载 Windows 64 位版](https://github.com/yizhilks/JMVideo/releases/download/v1.1.0/JMVideo-v1.1.0-Windows-x64.zip)** · [全部下载包及校验值](https://github.com/yizhilks/JMVideo/releases/latest) · [安装说明](docs/installation.md) · [常见问题](docs/faq.md)

![浅色主题下的解析界面](docs/screenshots/light.png)

<details>
<summary>查看深色主题和手机界面</summary>

<img src="docs/screenshots/dark.png" width="690" alt="深色主题">
<img src="docs/screenshots/mobile.png" width="270" alt="手机界面">

</details>

截图由浏览器测试生成，使用本地测试画面和模拟的作品信息。

## 下载方式

| 内容 | 如何保存 |
| --- | --- |
| 视频 | 选择可用画质，确认中转后由后端接收媒体。如音画分离，后端使用 FFmpeg 合并，再交给浏览器下载 |
| 封面 | 可直接从图片地址保存，也可选择服务器中转 |

支持批量粘贴、B 站分 P、解析历史和下载进度。默认每批最多 20 条链接，同时解析 3 条，一次中转 1 个文件。服务器中转会占用部署机器的带宽和临时磁盘空间。本机部署时，后端就运行在自己的电脑上。

仅处理自己创作或已获授权的内容。项目不提供账号登录功能，平台对访客开放的画质和资源可能变化。图集、独立音频下载和本地浏览器合并不在支持范围内。

## 快速开始

### Windows 免安装版

1. 下载上方 Windows 64 位版，完整解压到可写的新目录。GitHub 自动生成的 Source code 压缩包不包含运行环境。
2. 双击 `01-start.bat`。程序内置 Python 和依赖。若本机未安装 FFmpeg，首次运行会从 PyPI 下载约 39 MB 的组件并校验。
3. 浏览器自动打开 [本机首页](http://127.0.0.1:8080)。运行时保留命令行窗口，按 Ctrl+C 停止。

### Docker Compose

安装 Git 和 Docker Compose 后，在终端运行以下命令。

~~~bash
git clone https://github.com/yizhilks/JMVideo.git
cd JMVideo
docker compose up -d --build
~~~

打开 [本机首页](http://127.0.0.1:8080)。停止时在同一个目录执行 `docker compose down`。

### Python 源码

准备 Python 3.11 或更高版本，并确保命令行能运行 FFmpeg。进入源码根目录，在 Linux 或 macOS 上执行以下命令。

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
~~~

Windows PowerShell、后台服务和 Linux 开机启动见[安装说明](docs/installation.md)。

## 部署到服务器

**公开版没有访问密码**，默认仅监听本机。匿名会话用于区分各个页面的任务。要限制访问范围，请在公网入口对网页和 API 同时设置访问控制与用量限制。

- [配置参考](docs/configuration.md)涵盖端口、跨域来源、并发、磁盘、超时和清理策略。
- [部署指南](docs/deployment.md)介绍 Caddy 同域部署及 Cloudflare 静态前端配合独立后端的方式。只上传前端无法完成解析。
- [常见问题](docs/faq.md)说明连接失败、403、限流和下载中断的排查方法。

## 开发与测试

前端使用原生 HTML、CSS 和 JavaScript。后端使用 FastAPI 和 Uvicorn，媒体处理使用 yt-dlp、HTTPX 和 FFmpeg。前端位于 `frontend/`，后端位于 `server/`，部署模板位于 `deploy/`。

在装好依赖并激活虚拟环境后，可运行离线单元测试。浏览器测试还需要安装 Playwright 和 Chromium。

~~~bash
python -m unittest discover -s tests -v
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
~~~

测试使用模拟平台响应和本地媒体，不代表任意线上作品都能成功解析。请勿提交个人配置、浏览器凭据、签名媒体地址、证书或运行日志。

[更新记录](CHANGELOG.md) · [第三方组件与致谢](THIRD_PARTY_NOTICES.md)

本项目暂未指定许可证。第三方组件各自遵循上游许可。
