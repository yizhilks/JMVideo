# 第三方组件及来源

项目暂未为自有代码指定许可证。以下组件各自适用上游的许可证，第三方声明不构成本项目的授权条款。

| 组件 | 用途 | 上游及许可说明 |
| --- | --- | --- |
| CPython | Windows 便携运行环境 | [Python](https://www.python.org/downloads/windows/)，许可文本见 Windows 包内的 runtime/LICENSE.txt |
| FastAPI、Starlette | HTTP 接口与静态资源 | [FastAPI](https://github.com/fastapi/fastapi)、[Starlette](https://github.com/Kludex/starlette) |
| Uvicorn | ASGI 服务 | [Uvicorn](https://github.com/Kludex/uvicorn) |
| HTTPX | 请求公开元数据与媒体 | [HTTPX](https://github.com/encode/httpx) |
| yt-dlp | 平台提取和媒体传输 | [yt-dlp](https://github.com/yt-dlp/yt-dlp)，保留 Python 包的原始许可 |
| FFmpeg | 音画封装和流检查 | [FFmpeg](https://ffmpeg.org/legal.html)，由本机以独立程序调用，具体许可取决于构建配置 |
| imageio-ffmpeg | Windows 本地获取 FFmpeg 的来源 | [PyPI 0.8.2](https://pypi.org/project/imageio-ffmpeg/0.8.2/)，安装脚本只提取对应可执行文件 |
| Caddy | 可选 HTTPS 反向代理 | [Caddy](https://github.com/caddyserver/caddy)，仓库只提供配置模板 |
| Playwright | 开发时运行界面测试 | [Playwright](https://github.com/microsoft/playwright-python) |

Windows 包保留了依赖的 *.dist-info 元数据和随包提供的许可文件。FFmpeg 和 Caddy 可执行文件均未放入发布 ZIP。自行重新打包第三方软件前请检查对应版本的许可、源码及署名要求。

演示视频由 FFmpeg 的 testsrc2 测试图和无声声轨生成，测试封面取自该视频。浏览器测试使用本地演示文件和模拟的平台响应。
