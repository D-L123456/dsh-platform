import uvicorn
# 端口要和 frontend/vite.config.ts 的代理目标一致（默认 http://localhost:8000），
# 否则前端能打开、但所有 /api 请求都会失败。
uvicorn.run("app.main:app", host="0.0.0.0", port=8000)