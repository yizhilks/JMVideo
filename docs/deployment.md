# 部署指南

先在运行后端的机器上打开 http://127.0.0.1:8080/api/health ，确认返回的 service 为 JMVideo。需要常驻运行时请看[服务安装](installation.md)。以下域名均为示例，请换成自己的域名。

## 同一个域名提供网页和 API

这种方式只需一套服务。保留 frontend/config.js 中的空地址，后端会同时提供网页和接口。

1. 将 video.example.com 解析到运行 Caddy 的服务器。仅配置能连通的 IPv4 或 IPv6 地址。
2. 保持 JMVideo 监听 127.0.0.1:8080。Caddy 与后端运行在同一台主机上。公网只需为网站开放 TCP 80 和 443，勿公开 8080。
3. 参考 [Caddyfile](../deploy/caddy/Caddyfile) 第一段，把站点加入自己的 Caddy 配置。保留已有的其他站点。配置好访问控制后启动或重新加载 Caddy。
4. 从外网打开 https://video.example.com/api/health 和首页，确认 HTTPS 正常，再用已授权的短视频测试中转。

~~~caddyfile
video.example.com {
    reverse_proxy 127.0.0.1:8080
}
~~~

模板只负责反向代理，未配置身份验证。容器中如果后端看到代理网关地址，可能无法识别外部 HTTPS 来源。可将前端的完整 HTTPS 来源按下方示例加入允许列表，并在可信的入口限制请求。不要信任任意客户端传入的转发头。

## Cloudflare 静态前端与独立后端

适合需要独立更新前端的站点。示例中用户访问 https://video.example.com ，浏览器直接向 https://api.example.com 请求数据。准备一个能运行 Python 和 FFmpeg 的后端。

1. 将 api.example.com 指向后端服务器。初次检查可选择仅 DNS。使用 Caddyfile 第二段，将 /api/* 和 /file/* 转给本机 8080。确认 https://api.example.com/api/health 可访问。此模式下 API 根路径返回 404 属于预期。
2. 在后端项目根目录创建或修改 config.json，保留已有配置，加入下面的允许来源并重启。来源只包含协议、主机和非默认端口，末尾不加斜杠。
3. 修改前端 config.js。apiOrigin 只填后端来源，不加 /api。把 frontend 目录的内容或 Frontend 发布包解压后的内容作为静态资产上传到 Cloudflare Pages 或 Workers 静态资产项目。确保 index.html 在上传根目录。勿上传完整源码、后端目录或 config.json。
4. 将生产环境绑定到前端域名。打开正式域名，在开发者工具的网络面板确认 /api/health 和 /api/session 成功，再测试解析和下载。预览域名属于不同来源，默认不在允许列表内。

后端 config.json 示例

~~~json
{
  "allowed_origins": ["https://video.example.com"]
}
~~~

前端 config.js 示例

~~~js
window.JM_CONFIG = {
  apiOrigin: 'https://api.example.com',
  siteName: 'JM视频解析'
};
~~~

## 运行维护

- CORS 用于限制浏览器跨域读取，无法阻止独立客户端请求。只供小范围使用时，可放在私有网络中，或在反向代理处保护所有入口。开放前确认带宽和磁盘预算。
- 保留一个后端进程。匿名会话、任务和票据保存在进程内，重启会清空当前状态。升级前等待下载完成，备份自己的 config.json 并核对[新版配置](configuration.md)。
- 不要缓存 /api/* 和 /file/*。分享日志前删除请求头、下载票据、签名链接和个人信息。
- 下载占用后端上行带宽。1 Mbps 上行传输 10 MB 文件理论上约需 80 秒，实际可能更久。outbound_mbps 只用于页面估算。
