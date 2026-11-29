from pathlib import Path

p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 换组件 ----------
if 'ClusterGraph' not in s:
    old_imp = "import ForceGraph, { type FGEdge, type FGNode } from '@/components/graph/ForceGraph.vue'"
    assert old_imp in s, 'fg import'
    s = s.replace(
        old_imp,
        "import ClusterGraph from '@/components/graph/ClusterGraph.vue'\n"
        "import type { FGEdge, FGNode } from '@/components/graph/ForceGraph.vue'",
        1,
    )
    done.append('import')

# ---------- 2) 模板替换 ----------
old_tpl = """        <ForceGraph
          v-else
          ref="graphRef"
          :nodes="nodes"
          :edges="edges"
          :colors="colors"
          :height="graphH"
          @select="onSelect"
        />"""
new_tpl = """        <ClusterGraph
          v-else
          :nodes="nodes"
          :colors="colors"
          @select="onSelect"
        />"""
if old_tpl in s:
    s = s.replace(old_tpl, new_tpl, 1)
    done.append('template')

# ---------- 3) 工具条：静态图不需要缩放/重排 ----------
old_tools = """        <span v-if="isTeacher" class="bg-tools-sep" />
        <button type="button" title="缩小" @click="graphRef?.zoomOut()"><Minus :size="14" /></button>
        <button type="button" title="放大" @click="graphRef?.zoomIn()"><Plus :size="14" /></button>
        <button type="button" title="重新排布并复位" @click="graphRef?.fit()"><Crosshair :size="14" /></button>"""
if old_tools in s:
    s = s.replace(old_tools, """        <span class="bg-tools-hint">位置固定 · 点击节点看详情</span>""", 1)
    done.append('tools')

# ---------- 4) 去掉不再使用的引用 ----------
s = s.replace("import { BookOpen, Crosshair, FileText, Loader2, Maximize2, Minus, Plus, Upload } from 'lucide-vue-next'",
              "import { BookOpen, FileText, Loader2, Maximize2, Upload } from 'lucide-vue-next'")

s = s.replace("const graphRef = ref<InstanceType<typeof ForceGraph> | null>(null)\n", "")
s = s.replace(' :style="{ minHeight: graphH + \'px\' }"', '')

# graphH 只用于详情栏高度，静态图后不再需要
old_h = """const materialMeta = ref<MaterialMeta | null>(null)"""
# 保留 graphH（详情栏还在用 min-height 的话）；这里简单起见保留定义，避免连带改动
p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
print('graphRef left:', s.count('graphRef'), '| ForceGraph:', s.count('ForceGraph'))
