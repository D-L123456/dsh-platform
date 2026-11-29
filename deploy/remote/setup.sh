#!/usr/bin/env bash
# DSH 平台部署：只写 /opt/dsh 与新建 dsh 库 + dsh-backend.service。
# 不碰系统 nginx、不动现有数据库/服务/目录。
set -euo pipefail

APP=/opt/dsh
PKG=/opt/dsh-deploy.tar.gz
VENV=$APP/.venv
DBPASS="${DSH_DBPASS:?需要 DSH_DBPASS}"

step() { echo; echo "======== $* ========"; }

# ---------------------------------------------------------------- 1 解压
step "1/6 解压到 $APP"
mkdir -p "$APP" "$APP/logs"
tar -xzf "$PKG" -C "$APP"
echo "顶层内容: $(ls "$APP" | tr '\n' ' ')"

# ---------------------------------------------------------------- 2 前端
step "2/6 前端产物与环境变量"
if [ -d "$APP/frontend/dist-release" ]; then
  rm -rf "$APP/frontend/dist"
  cp -r "$APP/frontend/dist-release" "$APP/frontend/dist"
  chmod -R a+rX "$APP/frontend/dist"
  echo "dist 大小: $(du -sh "$APP/frontend/dist" | cut -f1)  文件数: $(find "$APP/frontend/dist" -type f | wc -l)"
else
  echo "缺少 frontend/dist-release，中止"; exit 1
fi

if [ -f /opt/dsh-env ]; then
  cp /opt/dsh-env "$APP/backend/.env"
  chmod 600 "$APP/backend/.env"
  echo ".env 已就位（$(grep -c '=' "$APP/backend/.env") 项）"
else
  echo "缺少 /opt/dsh-env，中止"; exit 1
fi

# ---------------------------------------------------------------- 3 数据库
step "3/6 数据库角色与库"
cat > /tmp/dsh_role.sql <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dsh') THEN
    CREATE ROLE dsh LOGIN PASSWORD '${DBPASS}';
  ELSE
    ALTER ROLE dsh LOGIN PASSWORD '${DBPASS}';
  END IF;
END
\$\$;
SQL
su postgres -c "psql -q -f /tmp/dsh_role.sql"
if su postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='dsh'\"" | grep -q 1; then
  echo "库 dsh 已存在"
else
  su postgres -c "createdb -O dsh dsh"
  echo "已创建库 dsh"
fi
rm -f /tmp/dsh_role.sql
su postgres -c "psql -tAc \"SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database WHERE datname='dsh'\""

# ---------------------------------------------------------------- 4 恢复
step "4/6 恢复数据（vector 表预期失败，属正常）"
set +e
PGPASSWORD="$DBPASS" psql -h 127.0.0.1 -U dsh -d dsh -v ON_ERROR_STOP=0 \
  -f "$APP/deploy/db/01-dump.sql" > /tmp/dsh_restore.log 2>&1
RC=$?
set -e
echo "psql 退出码: $RC"
echo "错误行数: $(grep -c '^ERROR' /tmp/dsh_restore.log || true)"
echo "--- 错误摘要（前 8 条）---"
grep '^ERROR' /tmp/dsh_restore.log | head -8 || true
echo "--- 表数量 ---"
su postgres -c "psql -d dsh -tAc \"SELECT count(*) FROM information_schema.tables WHERE table_schema='public'\""
echo "--- 关键数据量 ---"
su postgres -c "psql -d dsh -tAc \"SELECT 'users=' || count(*) FROM users\""
su postgres -c "psql -d dsh -tAc \"SELECT 'submissions=' || count(*) FROM stage_submissions\"" || true
su postgres -c "psql -d dsh -tAc \"SELECT 'courses=' || count(*) FROM courses\"" || true

# ---------------------------------------------------------------- 5 venv
step "5/6 Python 环境"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
"$VENV/bin/pip" install -q -r "$APP/backend/requirements.txt" \
  numpy PyMuPDF olefile -i https://pypi.tuna.tsinghua.edu.cn/simple
echo "已安装包数: $("$VENV/bin/pip" list --format=freeze 2>/dev/null | wc -l)"
"$VENV/bin/python" -c "import fastapi, uvicorn, sqlalchemy, asyncpg, numpy, fitz; print('关键依赖导入 OK')"

# ---------------------------------------------------------------- 6 systemd
step "6/6 systemd 服务"
install -m 644 /opt/dsh-backend.service /etc/systemd/system/dsh-backend.service
systemctl daemon-reload
systemctl enable dsh-backend >/dev/null 2>&1 || true
systemctl restart dsh-backend
sleep 6
systemctl is-active dsh-backend || true
echo "--- 最近日志 ---"
journalctl -u dsh-backend -n 20 --no-pager || true

echo
echo "======== 完成 ========"
