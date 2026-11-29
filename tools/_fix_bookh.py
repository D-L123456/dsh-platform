from pathlib import Path

p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

# 1) 画布高度跟随视口，避免图下面一大片空白
anchor = "const picked = ref<FGNode | null>(null)"
if 'graphH' not in s:
    assert anchor in s, 'picked anchor'
    s = s.replace(anchor, anchor + """
/** 画布高度跟着视口走：写死 640 时，高屏下整页下半截全是空白 */
const graphH = ref(640)
function syncH() {
  graphH.value = Math.max(520, window.innerHeight - 236)
}""", 1)
    done.append('ref')

# 2) 挂载时算高度 + 监听窗口
anchor2 = "onMounted(() => load())"
if anchor2 in s and 'syncH()' not in s.split('onMounted')[1][:200]:
    s = s.replace(anchor2, """onMounted(() => {
  syncH()
  window.addEventListener('resize', syncH)
  load()
})""", 1)
    done.append('mount')

# 3) 组件传高度 + 详情栏等高
s = s.replace(':height="640"', ':height="graphH"')
if 'minHeight: graphH' not in s:
    s = s.replace('<aside class="bg-detail">', '<aside class="bg-detail" :style="{ minHeight: graphH + \'px\' }">', 1)
    done.append('detail')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
