/**
 * 从现有前端 TS 数据文件中提取硬编码内容，输出 JSON。
 *
 * 这些文件是常规的 TS 字面量文件（只有 interface / type / const），
 * 因此用确定性剥离即可，无需引入 TS 编译器。
 *
 * 用法： node tools/extract_pack.mjs <srcDataDir> <outJson>
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

/** 剥离 TS 语法：去掉 import / interface / type / function，并把 export const 还原为 const。 */
function stripTs(src) {
  let s = src

  // 1) import 行
  s = s.replace(/^\s*import\s[^\n]*\n/gm, '')

  // 2) interface / type 块（用花括号配平）
  s = removeBlocks(s, /\bexport\s+interface\s+\w+[^{]*\{/g)
  s = removeBlocks(s, /\binterface\s+\w+[^{]*\{/g)

  // 3) 单行 / 多行 type 别名
  s = s.replace(/^\s*export\s+type\s+\w+[^\n]*$/gm, '')
  s = s.replace(/^\s*type\s+\w+\s*=\s*[^\n]*$/gm, '')

  // 4) 函数声明：直接截断（所需的数据常量都声明在函数之前）
  const fnIdx = s.search(/^\s*(?:export\s+)?(?:async\s+)?function\s+\w+/m)
  if (fnIdx >= 0) s = s.slice(0, fnIdx)

  // 5) export const -> const，并去掉类型注解
  s = s.replace(/\bexport\s+const\b/g, 'const')
  s = s.replace(/^(\s*)const\s+(\w+)\s*:\s*[^=\n]+=/gm, '$1const $2 =')

  // 6) 类型断言： `as const` / `as [number, number, number]` / `as Foo` / `as Foo[]`
  s = s.replace(/\s+as\s+(?:const|\[[^\]]*\]|[A-Za-z_$][\w$]*(?:\[\])?)/g, '')

  return s
}

/** 找到所有匹配 `head` 的块，并按花括号配平整体删除。 */
function removeBlocks(s, headRe) {
  let out = s
  let guard = 0
  while (guard++ < 500) {
    headRe.lastIndex = 0
    const m = headRe.exec(out)
    if (!m) break
    const start = m.index
    let i = m.index + m[0].length - 1 // 指向 '{'
    let depth = 0
    for (; i < out.length; i++) {
      const ch = out[i]
      if (ch === '{') depth++
      else if (ch === '}') {
        depth--
        if (depth === 0) { i++; break }
      }
    }
    out = out.slice(0, start) + out.slice(i)
  }
  return out
}

const [, , srcDir, outJson] = process.argv
if (!srcDir || !outJson) {
  console.error('用法: node tools/extract_pack.mjs <srcDataDir> <outJson>')
  process.exit(2)
}

const FILES = [
  'expData.ts',
  'careerData.ts',
  'challengeAnswers.ts',
  'mindmap.ts',
  'badges.ts',
  'knowledgeGraph.ts',
  'taskDetail.ts',
  'nodeInfo.ts',
]

const WANT = {
  'expData.ts': ['EXP_DATA', 'RADAR_DIMS', 'TASK_DIM_WEIGHTS', 'TASK_SKILL_MAP', 'TASK_REWARDS'],
  'careerData.ts': ['CATEGORY_INFO', 'CAREER_ITEMS'],
  'challengeAnswers.ts': ['CHALLENGE_ANSWERS'],
  'mindmap.ts': ['MMD'],
  'badges.ts': ['BADGES'],
  'knowledgeGraph.ts': ['ABILITIES', 'ECO_LEVEL_NAMES'],
  'taskDetail.ts': ['TASK_DETAIL'],
  'nodeInfo.ts': ['NODE_INFO'],
}

const result = {}
const report = []

for (const f of FILES) {
  const names = WANT[f] || []
  const path = join(srcDir, f)
  let code
  try {
    code = readFileSync(path, 'utf8')
  } catch {
    report.push({ file: f, status: 'missing', names: [] })
    continue
  }
  // 处理 Set 字面量（JSON 无法序列化）
  const stripped = stripTs(code)

  // 只取我们要的变量，其它（如 buildGraph 内部依赖）忽略
  const body = `
    ${stripped}
    const __out = {};
    ${names.map(n => `try { __out[${JSON.stringify(n)}] = (typeof ${n} !== 'undefined') ? ${n} : null } catch(e) { __out[${JSON.stringify(n)}] = null }`).join('\n')}
    return __out;
  `
  try {
    const fn = new Function(body)
    const got = fn()
    const found = []
    for (const [k, v] of Object.entries(got)) {
      if (v === null || v === undefined) continue
      if (v instanceof Set) { got[k] = [...v]; }
      found.push(k)
    }
    result[f] = JSON.parse(JSON.stringify(got, (key, val) => (val instanceof Set ? [...val] : val)))
    report.push({ file: f, status: 'ok', names: found })
  } catch (e) {
    report.push({ file: f, status: `error: ${e.message}`, names: [] })
    result[f] = {}
  }
}

writeFileSync(outJson, JSON.stringify(result, null, 2), 'utf8')
console.log('提取结果：')
for (const r of report) {
  console.log(`  ${r.file.padEnd(22)} ${r.status.padEnd(28)} ${r.names.join(', ')}`)
}
console.log(`\n已写入 ${outJson}`)
