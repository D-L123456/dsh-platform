#!/usr/bin/env bash
# ============================================================
# DSH 平台 · 裸机一键部署（Ubuntu 22.04 / 24.04 / Debian 12）
#
# 用法：
#   sudo bash deploy/bare/install.sh                    # 装到 /opt/dsh
#   sudo APP_DIR=/srv/dsh bash deploy/bare/install.sh   # 换目录
#
# 幂等：重复执行不会重建库、不覆盖已有 .env、不重复灌数据。
# ============================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/dsh}"
DB_NAME="${DB_NAME:-opengauss_training}"
SVC_USER="${SVC_USER:-dsh}"
PY_BIN="${PY_BIN:-python3}"
PG_VER="${PG_VER:-16}"

c_ok()   { printf '\033[1;32m  ✓ %s\033[0m\n' "$*"; }
c_info() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
c_warn() { printf '\033[1;33m  ! %s\033[0m\n' "$*"; }
die()    { printf '\033[1;31m  ✗ %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" = "0" ] || die "请用 root 执行：sudo bash $0"
[ -d "$APP_DIR/backend/app" ] || die "$APP_DIR 下没有 backend/app，先解压部署包到该目录"
[ -f "$APP_DIR/deploy/db/01-dump.sql" ] || die "缺少 $APP_DIR/deploy/db/01-dump.sql"

# ------------------------------------------------------------
c_info "1/7 安装系统依赖（Python / PostgreSQL+pgvector / nginx）"
# ------------------------------------------------------------
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl ca-certificates gnupg lsb-release \
    python3 python3-venv python3-pip nginx >/dev/null

# pgvector 不在 Ubuntu 默认源里，走 PGDG 官方源（必须先于 postgresql 安装）
if ! dpkg -s "postgresql-${PG_VER}-pgvector" >/dev/null 2>&1; then
  install -d /usr/share/postgresql-common/pgdg
  curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
      https://www.postgresql.org/media/keys/ACCC4CF8.asc
  . /etc/os-release
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] \
https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
      > /etc/apt/sources.list.d/pgdg.list
  apt-get update -qq
  apt-get install -y -qq "postgresql-${PG_VER}" "postgresql-${PG_VER}-pgvector" >/dev/null
else
  c_ok "pgvector 已安装"
fi
systemctl enable --now postgresql >/dev/null 2>&1 || true
systemctl is-active --quiet postgresql || die "PostgreSQL 没起来，看 journalctl -u postgresql"
c_ok "系统依赖就绪（PG $(sudo -u postgres psql -tAc 'show server_version' | cut -d. -f1)）"

# ------------------------------------------------------------
c_info "2/7 生成本地配置 backend/.env"
# ------------------------------------------------------------
ENV_FILE="$APP_DIR/backend/.env"
if [ -f "$ENV_FILE" ]; then
  c_warn "backend/.env 已存在，保留原配置（要改密码请手动编辑）"
  DB_PASS="$(sed -n 's#^DATABASE_URL=.*://[^:]*:\([^@]*\)@.*#\1#p' "$ENV_FILE" | head -1)"
  [ -n "$DB_PASS" ] || die "无法从 .env 解析出数据库密码"
else
  DB_PASS="$(openssl rand -hex 16)"
  JWT_SEC="$(openssl rand -hex 32)"
  cat > "$ENV_FILE" <<ENVEOF
# 由 deploy/bare/install.sh 生成于 $(date '+%F %T')
DATABASE_URL=postgresql+asyncpg://postgres:${DB_PASS}@127.0.0.1:5432/${DB_NAME}
JWT_SECRET=${JWT_SEC}
ACCESS_TOKEN_EXPIRE_HOURS=24

# 大模型：公网 MaaS（服务器能出网即可用）
LLM_API_URL=https://api.modelarts-maas.com/v2/chat/completions
LLM_API_KEY=
LLM_MODEL=qwen3-32b
EMBEDDING_API_URL=https://api.modelarts-maas.com/v1/embeddings
EMBEDDING_API_KEY=
EMBEDDING_MODEL=bge-m3

# 校内网关：公网连不上，留空即可（仅教材 OCR 导入受影响）
GATEWAY_BASE_URL=
GATEWAY_API_KEY=
GATEWAY_OCR_MODEL=PaddleOCR-VL-1.5
GATEWAY_VL_MODEL=Qwen3-VL-32B-Instruct
GATEWAY_TEXT_MODEL=DeepSeek-V3.1-W8A8

# 公网必守：不执行学生代码
RUNTIME_BACKEND=off
ENVEOF
  chmod 600 "$ENV_FILE"
  c_ok "已生成（JWT 与数据库密码均为随机值）"
fi

# ------------------------------------------------------------
c_info "3/7 建库并恢复数据"
# ------------------------------------------------------------
sudo -u postgres psql -qc "ALTER USER postgres PASSWORD '${DB_PASS}';" >/dev/null
if sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  c_ok "数据库 ${DB_NAME} 已存在"
else
  sudo -u postgres createdb -E UTF8 -T template0 "${DB_NAME}"
  c_ok "已创建数据库 ${DB_NAME}"
fi

TBL=$(sudo -u postgres psql -d "${DB_NAME}" -tAc \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'" | tr -d ' ')
if [ "${TBL:-0}" -lt 10 ]; then
  echo "     正在恢复 dump（约 17MB / 1030 张表，30~60 秒）…"
  sudo -u postgres psql -d "${DB_NAME}" -q -v ON_ERROR_STOP=1 \
      -f "$APP_DIR/deploy/db/01-dump.sql" > /tmp/dsh-dump.log 2>&1 \
      || { c_warn "恢复失败，最后 20 行："; tail -20 /tmp/dsh-dump.log; die "dump 恢复失败"; }
  USERS=$(sudo -u postgres psql -d "${DB_NAME}" -tAc "SELECT count(*) FROM users" | tr -d ' ')
  c_ok "已恢复：${USERS} 个用户"
else
  c_ok "库里已有 ${TBL} 张表，跳过恢复"
fi

# ------------------------------------------------------------
c_info "4/7 安装 Python 依赖（venv）"
# ------------------------------------------------------------
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  "$PY_BIN" -m venv "$APP_DIR/venv"
  c_ok "venv 已创建（$($APP_DIR/venv/bin/python -V)）"
fi
"$APP_DIR/venv/bin/pip" install -q --upgrade pip >/dev/null
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt"
c_ok "依赖安装完成（$( "$APP_DIR/venv/bin/pip" list 2>/dev/null | wc -l ) 个包）"

# ------------------------------------------------------------
c_info "5/7 创建运行用户与目录权限"
# ------------------------------------------------------------
id -u "$SVC_USER" >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -d "$APP_DIR" "$SVC_USER"
mkdir -p "$APP_DIR/backend/data/materials" "$APP_DIR/backend/static" "$APP_DIR/packs"
chown -R "$SVC_USER:$SVC_USER" \
    "$APP_DIR/backend/data" "$APP_DIR/backend/static" "$APP_DIR/packs" "$ENV_FILE"
chmod 600 "$ENV_FILE"
# nginx 要能穿过目录读到 dist
chmod 755 "$APP_DIR" "$APP_DIR/frontend" 2>/dev/null || true

# 前端产物：优先用包里预构建的 dist-release，避免服务器装 Node
if [ -d "$APP_DIR/frontend/dist-release" ]; then
  rm -rf "$APP_DIR/frontend/dist"
  cp -r "$APP_DIR/frontend/dist-release" "$APP_DIR/frontend/dist"
  chmod -R a+rX "$APP_DIR/frontend/dist"
  c_ok "前端产物就位（$(du -sh "$APP_DIR/frontend/dist" | cut -f1)）"
elif [ -f "$APP_DIR/frontend/dist/index.html" ]; then
  chmod -R a+rX "$APP_DIR/frontend/dist"
  c_ok "前端产物已存在"
else
  die "找不到前端产物：请把 frontend/dist-release 一起上传（本地 npm run build 的产物）"
fi

# ------------------------------------------------------------
c_info "6/7 注册 systemd 服务"
# ------------------------------------------------------------
sed -e "s#__APP_DIR__#$APP_DIR#g" -e "s#__SVC_USER__#$SVC_USER#g" \
    "$APP_DIR/deploy/bare/dsh-backend.service" > /etc/systemd/system/dsh-backend.service
systemctl daemon-reload
systemctl enable dsh-backend >/dev/null
systemctl restart dsh-backend

echo -n "     等待后端启动"
for i in $(seq 1 30); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo; c_ok "后端已在 127.0.0.1:8000 就绪"; break
  fi
  echo -n "."
  sleep 2
  [ "$i" = "30" ] && { echo; journalctl -u dsh-backend -n 30 --no-pager; die "后端启动超时"; }
done

# ------------------------------------------------------------
c_info "7/7 配置 nginx"
# ------------------------------------------------------------
sed -e "s#__APP_DIR__#$APP_DIR#g" \
    "$APP_DIR/deploy/bare/nginx-dsh.conf" > /etc/nginx/sites-available/dsh
ln -sf /etc/nginx/sites-available/dsh /etc/nginx/sites-enabled/dsh
rm -f /etc/nginx/sites-enabled/default
nginx -t >/dev/null 2>&1 || { nginx -t; die "nginx 配置有误"; }
systemctl enable --now nginx >/dev/null 2>&1 || true
systemctl reload nginx
c_ok "nginx 已加载站点配置"

# ------------------------------------------------------------
echo
c_info "部署完成，自检结果："
printf '  后端健康   : %s\n' "$(curl -fsS --max-time 5 http://127.0.0.1:8000/health || echo '失败')"
printf '  前端首页   : HTTP %s\n' "$(curl -o /dev/null -s -w '%{http_code}' --max-time 5 http://127.0.0.1/)"
printf '  SPA 深链   : HTTP %s\n' "$(curl -o /dev/null -s -w '%{http_code}' --max-time 5 http://127.0.0.1/classes)"
printf '  API 反代   : HTTP %s\n' "$(curl -o /dev/null -s -w '%{http_code}' --max-time 5 http://127.0.0.1/api/v1/catalog/courses)"
echo
echo "  下一步："
echo "    1) 编辑 $ENV_FILE 填 LLM_API_KEY / EMBEDDING_API_KEY，然后 systemctl restart dsh-backend"
echo "    2) 有域名就改 /etc/nginx/sites-available/dsh 的 server_name，再 certbot --nginx"
echo "    3) 看日志：journalctl -u dsh-backend -f"
