#!/usr/bin/env python
"""
SSH 本地端口转发：把本地 13333 映射到服务器 127.0.0.1:3333。
用于安全组未开时做端到端验证。Ctrl-C 结束。
用法：
    DSH_SSH_PASS='xxx' python tools/remote_tunnel.py [本地端口] [远程主机] [远程端口]
"""
import os
import select
import socket
import sys
import threading

import paramiko

HOST = os.environ.get("DSH_HOST", "121.36.61.216")
PORT = int(os.environ.get("DSH_SSH_PORT", "22"))
USER = os.environ.get("DSH_SSH_USER", "root")
PASS = os.environ.get("DSH_SSH_PASS", "")

LPORT = int(sys.argv[1]) if len(sys.argv) > 1 else 13333
RHOST = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
RPORT = int(sys.argv[3]) if len(sys.argv) > 3 else 3333


def main():
    if not PASS:
        sys.exit("缺少 DSH_SSH_PASS")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=HOST, port=PORT, username=USER, password=PASS,
        timeout=20, look_for_keys=False, allow_agent=False,
    )
    transport = client.get_transport()

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", LPORT))
    server.listen(16)
    print(f"隧道已就绪: http://127.0.0.1:{LPORT}/  ->  {RHOST}:{RPORT}", flush=True)

    def pipe(src, dst):
        try:
            while True:
                r, _, _ = select.select([src], [], [], 1.0)
                if not r:
                    continue
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                if hasattr(dst, "shutdown_write"):
                    dst.shutdown_write()
                else:
                    dst.shutdown(socket.SHUT_WR)
            except Exception:  # noqa: BLE001
                pass

    while True:
        conn, addr = server.accept()

        def handle(c=conn):
            try:
                chan = transport.open_channel(
                    "direct-tcpip", (RHOST, RPORT), c.getpeername(), timeout=15
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[拒绝] {exc}", flush=True)
                c.close()
                return
            threading.Thread(target=pipe, args=(c, chan), daemon=True).start()
            threading.Thread(target=pipe, args=(chan, c), daemon=True).start()

        threading.Thread(target=handle, daemon=True).start()


if __name__ == "__main__":
    main()
