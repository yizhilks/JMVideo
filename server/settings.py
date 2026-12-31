"""Defaults for a single local instance. Only the frontend directory is served."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.1.0'


def load_settings(path=ROOT / 'config.json'):
    cfg = json.loads((ROOT / 'config.example.json').read_text('utf8'))
    if path.is_file():
        changes = json.loads(path.read_text('utf-8-sig'))
        if not isinstance(changes, dict) or changes.keys() - cfg.keys():
            raise ValueError('配置格式不符，请从 config.example.json 创建新版配置')
        cfg.update(changes)
    if 'JM_BIND' in os.environ:
        cfg['host'] = os.environ['JM_BIND']
    if 'JM_PORT' in os.environ:
        cfg['port'] = int(os.environ['JM_PORT'])
    for name, value in cfg.items():
        if name in ('host', 'site_name'):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name)
        elif name == 'allowed_origins':
            if not isinstance(value, list):
                raise ValueError(name)
            for origin in value:
                url = urlsplit(origin)
                if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
                        or origin != f'{url.scheme}://{url.netloc}' or '*' in origin):
                    raise ValueError('allowed_origins 只允许完整来源，不含路径、通配符或尾斜杠')
        elif type(value) is not int or value < (0 if name == 'outbound_mbps' else 1):
            raise ValueError(name)
    if cfg['port'] > 65535:
        raise ValueError('port')
    return cfg


cfg = load_settings()
