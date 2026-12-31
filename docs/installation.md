# 安装和启动

## Windows x64 免安装包

从 Releases 下载 Windows-x64.zip。完整解压到一个全新的、当前用户可写的目录。不要覆盖其他实例，也不要导入旧版本的个人配置。

| 文件 | 操作 |
|---|---|
| 01-start.bat | 在窗口中运行，自动打开网页。按 Ctrl+C 停止 |
| 02-background.bat | 在后台启动，浏览器访问 http://127.0.0.1:8080 |
| 03-stop.bat | 请求停止手动启动的实例 |
| 04-service-install.bat | 以管理员身份注册并启动 JMVideoCommunity 服务 |
| 05-service-remove.bat | 以管理员身份停止并注销该服务 |
| 06-test.bat | 运行离线功能测试，缺少 FFmpeg 时先获取组件 |

首次运行会优先查找 tools/ffmpeg.exe 或系统 PATH 中的 ffmpeg.exe。都没有时从 PyPI 下载经 SHA-256 校验的 Windows x64 软件包，约 39 MB。网络受限时也可自行从可信来源获取 FFmpeg 并放进 tools 文件夹。Python 和项目依赖已包含在便携版中。

开机自启可选。先确认命令行版本可以使用，用 03-stop.bat 停止旧进程，再运行 04-service-install.bat。服务以 LocalService 运行，仅支持 host 为 127.0.0.1。它需要程序目录的读取和执行权限以及 logs、temp 的写入权限。不要放在其他用户可写的共享目录。卸载服务不会自动还原这些权限。更换路径前先卸载服务。若 Windows 标记压缩包来自互联网，请先核对校验值与文件来源。

## Python 源码

需要 Python 3.11 或更新版本，推荐 3.13，并在 PATH 中提供 FFmpeg。在项目根目录操作。

Linux 或 macOS

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
~~~

Windows PowerShell

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --open
~~~

浏览器访问 http://127.0.0.1:8080 。启动脚本使用单进程管理内存中的任务、票据与文件锁。不要对同一个目录启动多个实例或多个 Uvicorn worker。

## Docker Compose

在源码根目录执行 docker compose up -d --build。默认仅绑定宿主机本地 8080。运行 docker compose logs -f 查看日志，运行 docker compose down 停止并移除容器。临时媒体不持久化。需要自定义配置时先创建 config.json，再取消 docker-compose.yml 内挂载配置的两行注释，重建容器。

## Linux 服务

先按源码方式验证。示例服务假设项目位于 /opt/jmvideo，虚拟环境位于其中的 .venv，并使用专用系统账号 jmvideo。确保账号能读取程序、执行虚拟环境，并创建可写的 logs、temp 两个目录。以下示例适用于使用 systemd 的主机。

~~~bash
sudo useradd --system --user-group --home-dir /opt/jmvideo --shell /usr/sbin/nologin jmvideo
sudo install -d -o jmvideo -g jmvideo /opt/jmvideo/logs /opt/jmvideo/temp
sudo install -m 0644 deploy/linux/jmvideo.service /etc/systemd/system/jmvideo.service
sudo systemctl daemon-reload
sudo systemctl enable --now jmvideo
sudo systemctl status jmvideo
~~~

已有服务账号时跳过第一条。读取服务日志可用 journalctl -u jmvideo。移除时先执行 sudo systemctl disable --now jmvideo，再移除对应的 unit 文件并重载 systemd。
