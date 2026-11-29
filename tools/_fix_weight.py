from pathlib import Path

p = Path('D:/DSH/frontend/src/views/StudioView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ============ 1) setWeight：不再替用户均分其余兄弟 ============
old = """function setWeight(node: Node, raw: number | string | null) {
  const v = raw === '' || raw === null ? null : Math.max(0, Math.min(100, Number(raw)))
  if (v === null || Number.isNaN(v)) {
    node.weight = null
    shareEvenly(node.parent || '')
    return
  }
  node.weight = v
  const sibs = childrenOf(node.parent || '').filter((k) => k.id !== node.id)
  const rest = Math.max(0, 100 - v)
  if (sibs.length) {
    const share = Math.round((rest / sibs.length) * 10) / 10
    for (const k of sibs) k.weight = share
  }
  dirty.value = true
}"""
new = """/** 把一组兄弟节点里「没设过」的，按当前显示值落成实际数值。
 *
 *  之前这里没有这一步，用户填 20 之后另外两个还是"未设置"，
 *  显示上却仍是均分值，看起来像"我的输入没生效"。
 */
function materializeWeights(parentId: string) {
  const kids = childrenOf(parentId)
  if (!kids.length) return
  const unset = kids.filter((k) => typeof k.weight !== 'number')
  if (!unset.length) return
  const setSum = kids.reduce((a, k) => a + (typeof k.weight === 'number' ? (k.weight as number) : 0), 0)
  const rest = Math.max(0, 100 - setSum)
  const share = Math.round((rest / unset.length) * 10) / 10
  for (const k of unset) k.weight = share
}

/** 改一个知识点的权重。
 *
 *  **只改这一个**，不碰兄弟节点 —— 老师要的是 20 / 30 / 50 这种分配，
 *  如果每改一次就把剩下的平均掉，就永远填不出这种比例。
 *  合计不等于 100 只提示、不拦截（保存时后端按比例归一化）。
 */
function setWeight(node: Node, raw: number | string | null) {
  const v = raw === '' || raw === null ? null : Math.max(0, Math.min(100, Number(raw)))
  materializeWeights(node.parent || '')
  node.weight = v === null || Number.isNaN(v) ? null : v
  dirty.value = true
}

/** 把差额补给最后一个知识点，一键把合计凑成 100 */
function fillRest(parentId: string) {
  const kids = childrenOf(parentId)
  if (!kids.length) return
  const shown = kids.map((k) => weightOf(k))
  kids.forEach((k, i) => { k.weight = shown[i] })
  const sum = shown.reduce((a, b) => a + b, 0)
  const rest = Math.round((100 - sum) * 10) / 10
  if (rest !== 0) {
    const last = kids[kids.length - 1]
    last.weight = Math.round(((last.weight || 0) + rest) * 10) / 10
  }
  dirty.value = true
}"""
if old in s:
    s = s.replace(old, new)
    done.append('setWeight')

# ============ 2) scopeId：当前权重面板操作的是哪一组 ============
old2 = "const parentName = (id: string) => nodes.value.find((n) => n.id === id)?.name || id"
new2 = """const parentName = (id: string) => nodes.value.find((n) => n.id === id)?.name || id
/** 当前权重面板操作的那一组：选中知识点 → 它所属的能力；选中能力 → 它自己 */
const scopeId = computed(() => (selected.value?.parent ? selected.value.parent : selected.value?.id || ''))"""
if old2 in s:
    s = s.replace(old2, new2)
    done.append('scopeId')

# ============ 3) 模板：选中能力时列出所有知识点逐行分配 ============
old3 = """            <div v-if="selected.parent" class="st-weight-row">
              <input
                class="st-input st-weight-input"
                type="number" min="0" max="100" step="1"
                :value="weightOf(selected)"
                @change="setWeight(selected, ($event.target as HTMLInputElement).value)"
              />
              <span class="st-weight-unit">%</span>
              <button class="st-btn" type="button" @click="shareEvenly(selected.parent || '')">均分</button>
            </div>
            <button
              v-else class="st-btn st-weight-all" type="button"
              :disabled="!siblingCount(selected.id)"
              @click="shareEvenly(selected.id)"
            >均分给每个知识点</button>

            <p class="st-weight-hint">
              {{ selected.parent
                ? '同一能力下所有知识点的权重合计 100%；改一个，其余自动分掉剩下的。'
                : '权重决定每个知识点对这项能力的贡献：全部做完才等于 100%。' }}
            </p>"""
new3 = """            <!-- 选中的是知识点：只改这一个 -->
            <div v-if="selected.parent" class="st-weight-row">
              <input
                class="st-input st-weight-input"
                type="number" min="0" max="100" step="1"
                :value="weightOf(selected)"
                @change="setWeight(selected, ($event.target as HTMLInputElement).value)"
              />
              <span class="st-weight-unit">%</span>
            </div>

            <!-- 选中的是能力：把下面每个知识点一次列出来，逐行填 -->
            <ul v-else-if="childrenOf(selected.id).length" class="st-wdist">
              <li v-for="k in childrenOf(selected.id)" :key="k.id">
                <span class="st-wdist-name" :title="k.name">{{ k.name }}</span>
                <input
                  class="st-input st-weight-input"
                  type="number" min="0" max="100" step="1"
                  :value="weightOf(k)"
                  @change="setWeight(k, ($event.target as HTMLInputElement).value)"
                />
                <span class="st-weight-unit">%</span>
              </li>
            </ul>
            <p v-else class="st-weight-hint">这项能力下还没有知识点，先添加一个再分配权重。</p>

            <div class="st-weight-acts">
              <button class="st-btn" type="button" :disabled="!siblingCount(scopeId)" @click="shareEvenly(scopeId)">均分</button>
              <button class="st-btn" type="button" :disabled="!siblingCount(scopeId)" @click="fillRest(scopeId)">补足到 100</button>
            </div>

            <p class="st-weight-hint">
              直接填每个知识点的占比（如 20 / 30 / 50），改哪个就是哪个，不会动其他项。
            </p>"""
if old3 in s:
    s = s.replace(old3, new3)
    done.append('panel')

# 头部：合计改用 scopeId，且只在不为 100 时变警示色
old4 = """              <b :class="{ warn: selected.parent && Math.abs(weightSum(selected.parent) - 100) > 0.5 }">
                {{ selected.parent ? weightSum(selected.parent) : weightSum(selected.id) }}%
              </b>"""
new4 = """              <b :class="{ warn: weightSum(scopeId) !== 100 }">{{ weightSum(scopeId) }}%</b>"""
if old4 in s:
    s = s.replace(old4, new4)
    done.append('sum')

# ============ 4) 样式：权重分配列表 ============
old5 = """.st-weight-row .st-btn { white-space: nowrap; }"""
new5 = """.st-weight-row .st-btn { white-space: nowrap; }
/* 能力下逐行分配：名称 + 输入 + % （三列，输入框右对齐好对齐小数点） */
.st-wdist { list-style: none; margin: 4px 0 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }
.st-wdist li {
  display: grid; grid-template-columns: minmax(0, 1fr) 62px 11px;
  align-items: center; gap: 6px;
}
.st-wdist-name {
  font-size: 12px; color: var(--ink-700);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.st-weight-acts { display: flex; gap: 6px; margin-top: 9px; }
.st-weight-acts .st-btn { flex: 1 1 0; padding: 5px 0; }"""
if old5 in s:
    s = s.replace(old5, new5)
    done.append('css')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
