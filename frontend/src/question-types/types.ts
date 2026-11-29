/**
 * 题型插件的前端契约。
 *
 * `QuestionTypeMeta` 与后端 `QuestionType.to_meta()` 一一对应；
 * `RendererProps` 是所有学生端渲染器组件统一的 props 形状（item + v-model）。
 */
import type { QuestionItem, Verdict } from '@/api/course'

export type QuestionTypeCategory =
  | 'objective'
  | 'subjective'
  | 'lab'
  | 'structure'
  | 'interactive'
  | string

export interface QuestionTypeMeta {
  /** 题型 id，如 choice / sql_guide */
  id: string
  label: string
  icon: string
  category: QuestionTypeCategory
  description: string
  /** 出题表单的 JSON Schema（老师后台据此自动渲染） */
  editor_schema: Record<string, any>
  /** 学生端渲染器标识，默认等于 id */
  renderer: string
  /** 是否需要实验/代码运行环境 */
  needs_runtime: boolean
}

/** 所有渲染器组件共享的 props */
export interface RendererProps {
  /** 题目本体（type / payload 决定渲染方式） */
  item: QuestionItem
  /** 该题型的作答结构，通过 update:modelValue 回传 */
  modelValue: any
  /** 禁用全部交互（例如已提交或只读预览） */
  disabled?: boolean
  /** 判题结果（提交后由父组件回填） */
  verdict?: Verdict | null
}

/** 渲染器组件统一的事件签名 */
export type RendererEmits = {
  (e: 'update:modelValue', v: any): void
}
