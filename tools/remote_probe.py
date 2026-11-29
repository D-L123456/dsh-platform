#!/usr/bin/env python
"""
远程只读探测：不装包、不改配置、不写文件。
用法：
    DSH_SSH_PASS='xxx' python tools/remote_probe.py
    DSH_SSH_PASS='xxx' DSH_SSH_USER=root python tools/remote_probe.py
"""
import os
import sys

import paramiko

HOST = os.environ.get("DSH_HOST", "121.36.61.216")
PORT = int(os.environ.get("DSH_SSH_PORT", "22"))
USER = os.environ.get("DSH_SSH_USER", "root")
PASS = os.environ.get("DSH_SSH_PASS", "")

if not PASS:
    sys.exit("缺少 DSH_SSH_PASS")

CMDS = [
    ("身份",      "id; hostname"),
    ("系统",      "cat /etc/os-release 2>/dev/null | grep -E '^(PRETTY_NAME|VERSION_ID)='; uname -r; uname -m"),
    ("CPU/内存",  "nproc; free -m | head -3"),
    ("磁盘",      "df -h / /opt 2>/dev/null | grep -v Filesystem"),
    ("监听端口",  "ss -lntp 2>/dev/null || netstat -lntp 2>/dev/null"),
    ("运行中的服务", "systemctl list-units --type=service --state=running --no-pager --no-legend 2>/dev/null | awk '{print $1}' | head -30"),
    ("Python",    "for p in python3 python3.9 python3.10 python3.11 python3.12 python3.13; do command -v $p >/dev/null && echo \"$p -> $($p -V 2>&1)\"; done"),
    ("nginx",     "command -v nginx && nginx -v 2>&1; ls /etc/nginx/conf.d/ /etc/nginx/sites-enabled/ 2>/dev/null"),
    ("PostgreSQL", "command -v psql && psql --version; systemctl is-active postgresql 2>/dev/null; ls -d /usr/lib/postgresql/*/ 2>/dev/null"),
    ("pgvector",  "ls /usr/share/postgresql/*/extension/vector* 2>/dev/null | head -5 || echo '未找到 vector 扩展'"),
    ("Docker",    "command -v docker && docker --version 2>/dev/null; command -v docker-compose"),
    ("已有项目目录", "ls -la /opt /www /home 2>/dev/null | head -40"),
    ("包管理",    "command -v apt-get yum dnf 2>/dev/null; ls /etc/yum.repos.d/ 2>/dev/null | head -5"),
    ("防火墙",    "command -v ufw >/dev/null && ufw status 2>/dev/null | head -5; command -v firewall-cmd >/dev/null && firewall-cmd --state 2>/dev/null"),
]


def main():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"连接 {USER}@{HOST}:{PORT} ...")
    client.connect(
        hostname=HOST, port=PORT, username=USER, password=PASS,
        timeout=20, banner_timeout=20, auth_timeout=20,
        look_for_keys=False, allow_agent=False,
    )
    print("已连接\n")

    for name, cmd in CMDS:
        print("=" * 70)
        print(f"【{name}】")
        print("-" * 70)
        try:
            _, stdout, stderr = client.exec_command(cmd, timeout=25)
            out = stdout.read().decode("utf-8", "replace").rstrip()
            err = stderr.read().decode("utf-8", "replace").rstrip()
            body = out if out else err
            print(body if body else "(无输出)")
        except Exception as exc:  # noqa: BLE001
            print(f"(执行失败: {exc})")
        print()

    client.close()


if __name__ == "__main__":
    main()
