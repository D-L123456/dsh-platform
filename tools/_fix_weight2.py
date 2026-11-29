from pathlib import Path

p = Path('D:/DSH/frontend/src/views/StudioView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 保存前：权重合计不是 100 的组，明确告知会被按比例换算 ----------
old = """// ---------------- 保存 ----------------
async function saveGraph() {
  saving.value = true"""
new = """// ---------------- 保存 ----------------
/** 找出所有权重合计不等于 100 的能力分组（父节点 id → 合计） */
function unbalancedGroups(): { id: string; name: string; sum: number }[] {
  const out: { id: string; name: string; sum: number }[] = []
  const parents = new Set(nodes.value.filter((n) => n.parent).map((n) => n.parent as string))
  for (const pid of parents) {
    const kids = childrenOf(pid)
    if (!kids.length) continue
    // 全都没设过 = 均分，本来就是 100，不算不配平
    if (kids.every((k) => typeof k.weight !== 'number')) continue
    const sum = Math.round(kids.reduce((a, k) => a + weightOf(k), 0) * 10) / 10
    if (Math.abs(sum - 100) > 0.6) {
      out.push({ id: pid, name: parentName(pid), sum })
    }
  }
  return out
}

async function saveGraph() {
  // 权重合计不是 100 时保存后台会按比例换算，先把话说清楚
  const bad = unbalancedGroups()
  if (bad.length) {
    const lines = bad.slice(0, 4).map((g) => `· ${g.name}：${g.sum}%`).join('\\n')
    const more = bad.length > 4 ? `\\n…另外 ${bad.length - 4} 项` : ''
    const ok = confirm(
      `以下能力的知识点权重合计不是 100%：\\n\\n${lines}${more}\\n\\n` +
      '保存时会按现有比例换算成 100%（比如 20/30 → 40/60）。\\n' +
      '如果这不是你要的，点「取消」回去补足。'
    )
    if (!ok) return
  }
  saving.value = true"""
if old in s:
    s = s.replace(old, new)
    done.append('validate')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
