from pathlib import Path

p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

# 1) 引入流程条与角色
imp = "import { BookOpen, Crosshair, Maximize2, Minus, Plus } from 'lucide-vue-next'"
if "import FlowSteps" not in s:
    assert imp in s, 'import anchor'
    s = s.replace(imp, imp + "\nimport FlowSteps from '@/components/studio/FlowSteps.vue'\nimport { useUserStore } from '@/stores/user'", 1)
    done.append('import')

# 2) 角色判断
anchor = "const { manifest, loading, error, load, currentCourseId } = useSubjectPack()"
if 'isTeacher' not in s:
    assert anchor in s, 'store anchor'
    s = s.replace(anchor, anchor + """
const userStore = useUserStore()
/** 教师端走建课流程（顶部带流程条）；学生只看图，用返回按钮 */
const isTeacher = computed(() => userStore.role === 'teacher')""", 1)
    done.append('role')

# 3) 模板：流程条
old_tpl = '<div class="bg">\n    <header class="bg-head">'
new_tpl = """<div class="bg">
    <!-- 教师端：和能力图谱共用同一条流程条，知识图谱排在它后一步 -->
    <div v-if="isTeacher" class="bg-flow">
      <FlowSteps current="book" />
    </div>

    <header class="bg-head">"""
if 'bg-flow' not in s:
    assert old_tpl in s, 'template anchor'
    s = s.replace(old_tpl, new_tpl, 1)
    done.append('template')

# 4) 返回按钮只在学生端
old_back = '<button class="bg-back" type="button" @click="back()">← 返回</button>'
new_back = '<button v-if="!isTeacher" class="bg-back" type="button" @click="back()">← 返回</button>'
if 'v-if="!isTeacher" class="bg-back"' not in s:
    assert old_back in s, 'back anchor'
    s = s.replace(old_back, new_back, 1)
    done.append('back')

# 5) 流程条样式：顶到页面左右边缘
if '.bg-flow {' not in s:
    assert '\n.bg-head {' in s, 'style anchor'
    s = s.replace('\n.bg-head {', """
.bg-flow {
  margin: 0 calc(clamp(14px, 3vw, 36px) * -1) 14px;
}
.bg-head {""", 1)
    done.append('style')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE (already applied)')
