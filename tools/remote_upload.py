#!/usr/bin/env python
"""
上传文件到服务器（带进度）。
用法：
    DSH_SSH_PASS='xxx' python tools/remote_upload.py <本地文件> <远程路径>
"""
import os
import sys
import time

import paramiko

HOST = os.environ.get("DSH_HOST", "121.36.61.216")
PORT = int(os.environ.get("DSH_SSH_PORT", "22"))
USER = os.environ.get("DSH_SSH_USER", "root")
PASS = os.environ.get("DSH_SSH_PASS", "")


def main():
    if len(sys.argv) < 3:
        sys.exit("用法: remote_upload.py <本地文件> <远程路径>")
    if not PASS:
        sys.exit("缺少 DSH_SSH_PASS")

    local, remote = sys.argv[1], sys.argv[2]
    total = os.path.getsize(local)
    print(f"上传 {local}  ({total / 1048576:.1f} MB) -> {USER}@{HOST}:{remote}")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=HOST, port=PORT, username=USER, password=PASS,
        timeout=20, banner_timeout=20, auth_timeout=20,
        look_for_keys=False, allow_agent=False,
    )
    sftp = client.open_sftp()
    state = {"last": 0.0, "t0": time.time()}

    def cb(done, size):
        now = time.time()
        if now - state["last"] < 1.0 and done < size:
            return
        state["last"] = now
        pct = done * 100.0 / size if size else 0
        speed = done / max(now - state["t0"], 0.001) / 1048576
        eta = (size - done) / max(done / max(now - state["t0"], 0.001), 1) if done else 0
        print(f"  {pct:5.1f}%  {done / 1048576:6.1f}/{size / 1048576:.1f} MB  "
              f"{speed:5.2f} MB/s  ETA {eta:4.0f}s", flush=True)

    t = time.time()
    sftp.put(local, remote, callback=cb, confirm=True)
    st = sftp.stat(remote)
    print(f"完成: {st.st_size} 字节  用时 {time.time() - t:.1f}s")
    if st.st_size != total:
        print(f"警告: 大小不一致（本地 {total}）")
    sftp.close()
    client.close()


if __name__ == "__main__":
    main()
