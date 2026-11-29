/**
 * 题型渲染器入口：import 本模块即完成全部内置渲染器的注册。
 *
 * 用法：
 *   import { getRenderer } from '@/question-types'
 *
 * 后端新增题型时，只需在 BUILTIN_RENDERERS 里补一行。
 */
import type { Component } from 'vue'

import { registerRenderers } from './registry'

import Choice from './Choice.vue'
import MultiChoice from './MultiChoice.vue'
import Judge from './Judge.vue'
import FillBlank from './FillBlank.vue'
import FixBug from './FixBug.vue'
import LineMatch from './LineMatch.vue'
import Order from './Order.vue'
import TableDesign from './TableDesign.vue'
import SqlGuide from './SqlGuide.vue'
import SqlExec from './SqlExec.vue'
import CodeRun from './CodeRun.vue'
import ShortAnswer from './ShortAnswer.vue'

import './renderer.css'

/** 题型 id（与后端 question_types 插件 id 一一对应）-> 渲染器组件 */
export const BUILTIN_RENDERERS: Record<string, Component> = {
  choice: Choice,
  multi_choice: MultiChoice,
  judge: Judge,
  fill_blank: FillBlank,
  fix_bug: FixBug,
  line_match: LineMatch,
  order: Order,
  table_design: TableDesign,
  sql_guide: SqlGuide,
  sql_exec: SqlExec,
  code_run: CodeRun,
  short_answer: ShortAnswer,
}

registerRenderers(BUILTIN_RENDERERS)

export * from './registry'
export * from './types'
