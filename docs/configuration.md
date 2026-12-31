# 配置参考

程序先读取 config.example.json，再使用根目录下的 config.json 覆盖同名字段。只填需要修改的项即可。文件需为 UTF-8 JSON，不要写注释。修改后重启后端。

| 配置 | 默认值 | 用途 |
|---|---|---|
| site_name | JM视频解析 | 页面标题和站点名称 |
| host | 127.0.0.1 | 监听地址。只有明确需要外部访问时才修改 |
| port | 8080 | 监听端口 |
| allowed_origins | [] | 可跨域访问接口的前端来源列表。同域无需设置 |
| max_parallel_parse | 3 | 同时进行的解析请求上限。中转接收和发送共用一个通道 |
| max_batch | 20 | 页面每批链接上限。前端同时最多发出三条解析请求 |
| max_file_mb | 512 | 单个中转任务的文件上限，单位 MiB |
| max_temp_mb | 2048 | 临时目录总容量检查阈值，单位 MiB |
| reserve_disk_mb | 1024 | 预留可用磁盘空间，单位 MiB |
| cleanup_minutes | 30 | 成品或已结束任务的保留分钟数，每 30 秒检查一次 |
| parse_timeout_seconds | 80 | 单条解析超时秒数 |
| relay_timeout_seconds | 1200 | 服务器接收及合并超时秒数 |
| requests_per_minute | 120 | 每个来源 IP 一分钟内 API 与文件请求上限，包含进度查询 |
| outbound_mbps | 0 | 仅供弹窗估算下载时间，0 表示不估算，不限制网速 |

环境变量 JM_BIND 和 JM_PORT 优先于配置文件。Docker 镜像内固定监听 0.0.0.0 的 8080 端口，宿主机公开范围由端口映射决定。

静态网页通过 frontend/config.js 指定 apiOrigin 与 siteName。留空表示使用同域接口和服务端站名。分离部署时请阅读[部署说明](deployment.md)。

解析结果保留 5 分钟，匿名会话在空闲约 1 小时后过期。下载票据 60 秒内只能使用一次。刷新后无法恢复原任务，下载历史与当前页面的临时任务彼此独立。解析历史保存在当前浏览器中，可从历史对话框清空。
