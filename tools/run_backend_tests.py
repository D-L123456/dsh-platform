"""批量执行 backend/tests 下的测试脚本，收集通过/失败。

这些测试是脚本式的（`if __name__ == "__main__": raise SystemExit(...)`），
不是 pytest，所以统一用子进程跑、看退出码。

用法::

    python tools/run_backend_tests.py                 # 全部
    python tools/run_backend_tests.py authz soft      # 只跑名字含这些词的
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "backend" / "tests"
PY = sys.executable


def main() -> int:
    filters = sys.argv[1:]
    files = sorted(p for p in TESTS.glob("test_*.py") if not p.name.startswith("test__"))
    if filters:
        files = [f for f in files if any(k in f.name for k in filters)]

    results = []
    print(f"共 {len(files)} 个测试脚本\n" + "=" * 62)
    for f in files:
        t0 = time.time()
        try:
            r = subprocess.run(
                [PY, str(f)],
                cwd=str(ROOT / "backend"),
                capture_output=True,
                text=True,
                timeout=240,
                encoding="utf-8",
                errors="replace",
            )
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, out, err = 124, "", "超时 240s"
        dur = time.time() - t0

        tail = (out or err or "").strip().splitlines()
        last = next((x.strip() for x in reversed(tail) if x.strip()), "")
        status = "PASS" if code == 0 else ("TIMEOUT" if code == 124 else "FAIL")
        results.append({"name": f.name, "status": status, "code": code,
                        "seconds": round(dur, 1), "tail": last[:160]})
        mark = {"PASS": "✓", "FAIL": "✗", "TIMEOUT": "⏱"}[status]
        print(f"{mark} {f.name:<32} {status:<8} {dur:5.1f}s  {last[:70]}")
        if status != "PASS":
            # 失败时把最后 12 行打出来，便于定位
            for line in tail[-12:]:
                print("      " + line[:150])

    print("=" * 62)
    ok = sum(1 for r in results if r["status"] == "PASS")
    print(f"通过 {ok}/{len(results)}")

    out_path = ROOT / "logs" / "backend_test_results.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("明细:", out_path)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
