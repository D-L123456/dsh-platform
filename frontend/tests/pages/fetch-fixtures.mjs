// 抓取真实后端数据作为 SSR 冒烟的夹具
import { writeFileSync } from 'node:fs'
const API = process.env.SMOKE_API || 'http://127.0.0.1:8012/api/v1'
const out = (name, data) => {
  writeFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), JSON.stringify(data, null, 2), 'utf8')
  console.log(name, 'ok')
}
const j = async (p) => { const r = await fetch(API + p); if (!r.ok) throw new Error(p + ' -> ' + r.status); return r.json() }
out('courses', await j('/courses/'))
out('manifest', await j('/courses/discrete-math/manifest'))
out('manifest-database', await j('/courses/database/manifest'))
out('qtypes', await j('/question-types/'))
