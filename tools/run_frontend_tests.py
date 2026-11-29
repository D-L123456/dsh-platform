"""批量执行 tools/ 下的 Playwright 验证脚本，收集通过/失败。

用法::

    python tools/run_frontend_tests.py            # 全部 verify_* / e2e_*
    python tools/run_frontend_tests.py nav auth   # 只跑名字含这些词的
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
PY = sys.executable


def main() -> int:
    filters = sys.argv[1:]
    files = sorted(list(TOOLS.glob("verify_*.py")) + list(TOOLS.glob("e2e_*.py")))
    if filters:
        files = [f for f in files if any(k in f.name for k in filters)]

    results = []
    print(f"共 {len(files)} 个前端脚本\n" + "=" * 62)
    for f in files:
        t0 = time.time()
        try:
            r = subprocess.run(
                [PY, str(f)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=300,
                encoding="utf-8",
                errors="replace",
            )
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, out, err = 124, "", "超时 300s"
        dur = time.time() - t0

        tail = (out or err or "").strip().splitlines()
        last = next((x.strip() for x in reversed(tail) if x.strip()), "")
        # 退出码不可靠：很多 verify_*.py 结尾只 print 不 return，失败也是 0
        text = (out or "") + (err or "")
        fail_hits = sum(int(m.group(1)) for m in re.finditer(r"(\d+)\s*项失败", text) if int(m.group(1)) > 0)
        fail_hits += text.count("[FAIL]")
        if code == 124:
            status = "TIMEOUT"
        elif code != 0 or fail_hits > 0:
            status = "FAIL"
        else:
            status = "PASS"
        results.append({"name": f.name, "status": status, "code": code,
                        "seconds": round(dur, 1), "tail": last[:160]})
        mark = {"PASS": "✓", "FAIL": "✗", "TIMEOUT": "⏱"}[status]
        print(f"{mark} {f.name:<30} {status:<8} {dur:5.1f}s  {last[:66]}")
        if status != "PASS":
            for line in tail[-14:]:
                print("      " + line[:150])

    print("=" * 62)
    ok = sum(1 for r in results if r["status"] == "PASS")
    print(f"通过 {ok}/{len(results)}")

    out_path = ROOT / "logs" / "frontend_test_results.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("明细:", out_path)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
