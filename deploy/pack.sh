#!/usr/bin/env bash
# 打包"能部署的最小集合"，把 5.6GB 砍成 ~350MB。
# 用法：
#   bash deploy/pack.sh              # 含教材原始 PDF（约 350MB）
#   bash deploy/pack.sh --no-pdf     # 不含原始 PDF（约 165MB，溯源下载功能会缺文件）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$(date +%Y%m%d)"
OUT="$ROOT/dsh-deploy-$STAMP.tar.gz"

WITH_PDF=1
for a in "$@"; do
  case "$a" in
    --no-pdf) WITH_PDF=0 ;;
    *) echo "未知参数: $a" >&2; exit 1 ;;
  esac
done

cd "$ROOT"

EX=(--exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache'
    --exclude='frontend/public/gx' --exclude='frontend/public/textures'
    --exclude='backend/data/materials/*/source.pdf.orig')

if [ "$WITH_PDF" = "0" ]; then
  EX+=(--exclude='backend/data/materials/*/source.pdf')
fi

echo "打包中…（含 PDF=$WITH_PDF）"
tar -czf "$OUT" "${EX[@]}" \
  backend/app \
  backend/requirements.txt \
  backend/run_server.py \
  backend/data \
  backend/static \
  packs \
  deploy/Dockerfile.backend \
  deploy/Dockerfile.frontend \
  deploy/docker-compose.yml \
  deploy/nginx.conf \
  deploy/README.md \
  deploy/.env.example \
  deploy/db \
  deploy/bare \
  .dockerignore \
  frontend/src \
  frontend/dist-release \
  frontend/public/favicon.svg \
  frontend/public/ai-avatar.png \
  frontend/public/report-preview.html \
  frontend/public/*.png \
  frontend/index.html \
  frontend/package.json \
  frontend/package-lock.json \
  frontend/postcss.config.js \
  frontend/tailwind.config.js \
  frontend/tsconfig.json \
  frontend/tsconfig.node.json \
  frontend/vite.config.ts

SIZE=$(du -h "$OUT" | cut -f1)
echo "完成: $OUT  ($SIZE)"
echo
echo "上传:  scp $(basename "$OUT") root@<server>:/opt/"
echo "解压:  mkdir -p /opt/dsh && tar -xzf $(basename "$OUT") -C /opt/dsh"
echo
echo "方式 A（Docker）:"
echo "  cd /opt/dsh/deploy && cp .env.example .env && vi .env && docker compose up -d --build"
echo
echo "方式 B（裸机，不需要 Docker）:"
echo "  cd /opt/dsh && sudo bash deploy/bare/install.sh"
