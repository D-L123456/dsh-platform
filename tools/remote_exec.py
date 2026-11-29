#!/usr/bin/env python
"""
远程执行命令（只做你给的事，不额外改东西）。
用法：
    DSH_SSH_PASS='xxx' python tools/remote_exec.py "cmd1" "cmd2" ...
    DSH_SSH_PASS='xxx' DSH_SSH_USER=root python tools/remote_exec.py "uname -a"
"""
import os
import sys

import paramiko

HOST = os.environ.get("DSH_HOST", "121.36.61.216")
PORT = int(os.environ.get("DSH_SSH_PORT", "22"))
USER = os.environ.get("DSH_SSH_USER", "root")
PASS = os.environ.get("DSH_SSH_PASS", "")
TIMEOUT = int(os.environ.get("DSH_CMD_TIMEOUT", "120"))


def main():
    if len(sys.argv) < 2:
        sys.exit("用法: remote_exec.py \"命令1\" [\"命令2\" ...]")
    if not PASS:
        sys.exit("缺少 DSH_SSH_PASS")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=HOST, port=PORT, username=USER, password=PASS,
        timeout=20, banner_timeout=20, auth_timeout=20,
        look_for_keys=False, allow_agent=False,
    )

    rc_total = 0
    for idx, cmd in enumerate(sys.argv[1:], 1):
        if len(sys.argv) > 2:
            print(f"$ [{idx}] {cmd}")
        try:
            _, stdout, stderr = client.exec_command(cmd, timeout=TIMEOUT, get_pty=False)
            out = stdout.read().decode("utf-8", "replace")
            err = stderr.read().decode("utf-8", "replace")
            rc = stdout.channel.recv_exit_status()
            if out:
                print(out.rstrip())
            if err.strip():
                print("[stderr] " + err.rstrip())
            if rc != 0:
                print(f"[exit {rc}]")
                rc_total = rc
        except Exception as exc:  # noqa: BLE001
            print(f"[执行失败] {exc}")
            rc_total = 1

    client.close()
    sys.exit(rc_total)


if __name__ == "__main__":
    main()
