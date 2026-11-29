/**
 * 学生端渲染器注册表：题型 id -> Vue 组件。
 *
 * 与后端 `app/services/question_types` 的插件注册表对称：
 * 后端新增一个题型（带 renderer 标识），前端只要 registerRenderer 一个组件即可。
 */
import type { Component } from 'vue'

const renderers = new Map<string, Component>()

/** 注册（或覆盖）一个题型的渲染器 */
export function registerRenderer(id: string, comp: Component): void {
  if (!id) return
  renderers.set(id, comp)
}

/** 取某个题型的渲染器，未注册返回 undefined */
export function getRenderer(id: string): Component | undefined {
  return renderers.get(id)
}

/** 已注册的题型 id 列表 */
export function listRenderers(): string[] {
  return Array.from(renderers.keys())
}

/** 是否已注册该题型 */
export function hasRenderer(id: string): boolean {
  return renderers.has(id)
}

/** 批量注册：{ 题型id: 组件 } */
export function registerRenderers(map: Record<string, Component>): void {
  for (const [id, comp] of Object.entries(map)) registerRenderer(id, comp)
}
