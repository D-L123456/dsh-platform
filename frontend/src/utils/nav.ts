/**
 * 页面返回的统一策略。
 *
 * 背景（踩过的坑）：排行榜、知识图谱都用 `router.back()`，但页面被直接输入 URL
 * 打开、或从外部链接进来时没有历史记录，点了没反应——用户就卡在页面里。
 *
 * 规则：有上一页就退回去，没有就回首页。任何"返回"按钮都走这里，不要再直接
 * 调 `router.back()`。
 */
import type { Router } from 'vue-router'

export function canGoBack(): boolean {
  // vue-router 4 会在 history.state 里写 back 字段（没有上一页时是 null）
  try {
    const state = window.history.state as { back?: string | null } | null
    if (state && state.back) return true
  } catch {
    /* 读不到就按"没有历史"处理 */
  }
  return false
}

/** 返回上一页；没有历史则回首页（可指定兜底路径）。 */
export function goBackOrHome(router: Router, fallback = '/'): void {
  if (canGoBack()) router.back()
  else router.push(fallback)
}
