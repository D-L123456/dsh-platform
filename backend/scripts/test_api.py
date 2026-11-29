import sys, time, threading
sys.path.insert(0, '.')
from app.main import app
import uvicorn
import requests

def run_server():
    uvicorn.run(app, host='127.0.0.1', port=8000, log_level='error')

t = threading.Thread(target=run_server, daemon=True)
t.start()
time.sleep(5)

tests = ["1.1", "1.3.1", "2.1.1", "3.1", "5.1", "7.1", "8.1", "8.3"]
for node_id in tests:
    try:
        r = requests.get(f'http://127.0.0.1:8000/api/v1/textbook/chapter/{node_id}', timeout=10)
        d = r.json()
        ch_nums = [c["chapter_number"] for c in d["chapters"]]
        img_count = sum(len(c["images"]) for c in d["chapters"])
        print(f'  {node_id} -> Ch{ch_nums} ({img_count} imgs)')
    except Exception as e:
        print(f'  {node_id} -> Err: {e}')

try:
    r = requests.get('http://127.0.0.1:8000/static/images/ch1_img1_1e59f4b7.png', timeout=10)
    print(f'  Image: status={r.status_code} size={len(r.content)}')
except Exception as e:
    print(f'  Image Err: {e}')