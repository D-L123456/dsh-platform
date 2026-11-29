"""本地 mock 模型服务（仅测试用）：模拟 OpenAI 兼容的 chat/completions。

用途：真实模型全部不可用（modelarts 白名单不含、校内网关上游 500）时，
仍能把 AI 助学的前端链路（流式渲染、引用角标、追问）跑通。

用法：
    D:/python/python.exe tools/mock_llm_server.py [port]
然后把后端用环境变量指过来（不改 .env）：
    LLM_API_URL=http://127.0.0.1:8899/v1/chat/completions LLM_API_KEY=mock LLM_MODEL=mock-1 GATEWAY_API_KEY=
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8899

ANSWER = (
    "先看教材这一段：球虫卵囊排出体外后，需要在适宜的温度、湿度与有氧条件下完成**孢子化**，"
    "才具有感染性[1][2]。\n\n"
    "**关键条件**\n"
    "- 温度 20–30℃、湿度充足、有氧环境\n"
    "- 孢子化时间随温度变化，低温会显著延长\n\n"
    "**防治思路**\n"
    "1. 保持禽舍干燥、勤清粪，切断卵囊孢子化的环境\n"
    "2. 高发期做药物预防，注意轮换用药避免耐药\n"
    "3. 对照第 172 页「鸡球虫病」一节，把生活史和临床症状串起来看\n"
)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):  # noqa: N802
        try:
            n = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            # 必须 close：不写 Content-Length 又不分块时，客户端会一直等 EOF，
            # 测出来就是 ReadTimeout。
            self.send_header("Connection", "close")
            self.end_headers()
            step = 9
            for i in range(0, len(ANSWER), step):
                chunk = {"choices": [{"delta": {"content": ANSWER[i:i + step]}}]}
                self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
                time.sleep(0.015)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            self.close_connection = True
            return
        data = json.dumps({"choices": [{"message": {"content": ANSWER}}]}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # 静默
        pass


if __name__ == "__main__":
    print(f"mock llm on http://127.0.0.1:{PORT}/v1/chat/completions", flush=True)
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
