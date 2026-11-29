/**
 * 学科包消费层：加载 / 缓存 manifest，并记住当前学科包。
 *
 * manifest 与 loading 是模块级单例 —— 多个组件调用 useSubjectPack() 共享同一份数据，
 * 并发调用 load() 会被去重为一次请求。
 *
 * 用法：
 *   const { manifest, loading, error, load } = useSubjectPack()
 *   onMounted(() => load())            // 使用 localStorage 记住的学科包
 */
import { computed, ref } from 'vue'
import { getManifest, type Manifest, type QuestionItem, type StageDef } from '@/api/course'
import { applyCourseTheme, resetCourseTheme } from '@/composables/useCourseTheme'

/** localStorage 中记录当前学科包的键 */
export const COURSE_STORAGE_KEY = 'dsh_course_id'
/** 默认学科包 */
export const DEFAULT_COURSE_ID = 'database'

function readStoredCourseId(): string {
  try {
    const v = typeof localStorage !== 'undefined' ? localStorage.getItem(COURSE_STORAGE_KEY) : null
    return v && v.trim() ? v.trim() : DEFAULT_COURSE_ID
  } catch {
    return DEFAULT_COURSE_ID
  }
}

function persistCourseId(id: string): void {
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(COURSE_STORAGE_KEY, id)
  } catch {
    /* 隐私模式下忽略 */
  }
}

function errorMessage(e: any): string {
  return (
    e?.response?.data?.detail ||
    e?.response?.data?.message ||
    e?.message ||
    '学科包加载失败'
  )
}

// --------------------------------------------------------------------------
// 模块级共享状态
// --------------------------------------------------------------------------

const manifest = ref<Manifest | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)//: 403 = 没加入这门课 / 没被授权。和"加载失败"要分开显示，
//: 否则学生只会看到一句"加载失败"，不知道要去选课。
const forbidden = ref(false)
//: 记住的课程已经不存在（被删除/改名）。这种情况重试多少次都没用，
//: 必须清掉缓存并引导去选课中心，否则用户会一直撞在同一面墙上。
const courseMissing = ref(false)
const currentCourseId = ref<string>(readStoredCourseId())

let inflight: { id: string; promise: Promise<Manifest | null> } | null = null

/**
 * 让缓存的 manifest 失效（不清登录态）。
 *
 * 单独导出一个模块级函数，是给 `api/admin.ts` 的写接口拦截器用的：
 * 老师在同一个 SPA 会话里改完题、放行草稿，再去「预览学生视图」时走的是同页路由跳转，
 * 不会重新请求 manifest —— 不失效就会一直看到改之前的题目。
 */
export function invalidatePackCache(): void {
  manifest.value = null
  error.value = null
  courseMissing.value = false
  inflight = null
}

// --------------------------------------------------------------------------
// composable
// --------------------------------------------------------------------------

export function useSubjectPack() {
  const course = computed(() => manifest.value?.course ?? null)
  const levels = computed<any[]>(() => manifest.value?.levels ?? [])
  const abilityDims = computed<any[]>(() => manifest.value?.ability_dims ?? [])
  const stats = computed<any>(() => manifest.value?.stats ?? null)
  /** 有阶段配置的任务 id 列表 */
  const taskIds = computed<string[]>(() => Object.keys(manifest.value?.stages ?? {}))

  /** 切换当前学科包（持久化到 localStorage；不会自动发请求） */
  function setCurrentCourse(courseId: string): void {
    const id = (courseId || '').trim()
    if (!id) return
    if (id !== currentCourseId.value) {
      currentCourseId.value = id
      // 换了学科包，旧 manifest 立即失效，避免渲染出错学科的内容
      if (manifest.value && manifest.value.course?.id !== id) manifest.value = null
    }
    persistCourseId(id)
  }

  /** 拉取并缓存 manifest；不传 courseId 时使用当前学科包 */
  async function load(courseId?: string): Promise<Manifest | null> {
    const id = (courseId ?? currentCourseId.value ?? DEFAULT_COURSE_ID).trim() || DEFAULT_COURSE_ID
    setCurrentCourse(id)

    if (manifest.value && manifest.value.course?.id === id && !error.value) {
      return manifest.value
    }
    if (inflight && inflight.id === id) return inflight.promise

    loading.value = true
    error.value = null
    forbidden.value = false
    courseMissing.value = false

    const promise: Promise<Manifest | null> = getManifest(id)
      .then((m) => {
        // 代次守卫：响应回来时若已切到别的课，丢弃过期结果，避免 manifest/主题被旧课覆盖
        if (currentCourseId.value !== id) return m
        manifest.value = m
        if (m?.course?.id) persistCourseId(m.course.id)
        // 学科包自带主题 → 整站配色（老师只填内容/配色，界面不许写死颜色）
        applyCourseTheme(m?.course?.theme)
        return m
      })
      .catch((e: any) => {
        if (currentCourseId.value !== id) return null
        const detail = errorMessage(e)
        const status = e?.response?.status
        // 后端对"课程不在注册表里"的表述有几种，统一识别
        const missing =
          status === 404 || /课程不存在|尚未登记归属|学科包不存在/.test(String(detail))
        courseMissing.value = missing
        forbidden.value = status === 403
        if (missing) {
          // 把失效的记忆清掉，下次进来自动回落到默认课程，而不是重复报同一个错
          try {
            if (typeof localStorage !== 'undefined') localStorage.removeItem(COURSE_STORAGE_KEY)
          } catch {
            /* 隐私模式忽略 */
          }
          currentCourseId.value = DEFAULT_COURSE_ID
        }
        error.value = detail
        manifest.value = null
        resetCourseTheme()
        return null
      })
      .finally(() => {
        if (inflight && inflight.id === id && inflight.promise === promise) inflight = null
        loading.value = false
      })

    inflight = { id, promise }
    return promise
  }

  /**
   * 只把某一道答错的题换成备选题后重新拉清单。
   * 与 refresh() 的区别：带 retry_item，且**不写缓存**（它是一次性动作，
   * 缓存住会让下次进页面还是那道变式题）。
   */
  async function refreshWithRetry(itemId: string): Promise<Manifest | null> {
    const id = (currentCourseId.value || DEFAULT_COURSE_ID).trim()
    try {
      const m = await getManifest(id, undefined, itemId)
      if (currentCourseId.value === id) manifest.value = m
      return m
    } catch (e) {
      return null
    }
  }

  /** 强制重新拉取 */
  async function refresh(courseId?: string): Promise<Manifest | null> {
    manifest.value = null
    error.value = null
    return load(courseId ?? currentCourseId.value)
  }

  /** 切换学科包并立即加载 */
  async function switchCourse(courseId: string): Promise<Manifest | null> {
    setCurrentCourse(courseId)
    manifest.value = null
    return load(courseId)
  }

  /**
   * 让 manifest 缓存失效（不清登录态）。
   * 老师导入教材 / 改题目后调用：学生端是同页路由跳转，不会重新请求，
   * 不失效就会一直看到导入前的旧知识点。
   */
  function invalidate(): void {
    invalidatePackCache()
  }

  /** 清空缓存（例如登出） */
  function clear(): void {
    manifest.value = null
    error.value = null
    courseMissing.value = false
    inflight = null
    resetCourseTheme()
  }

  // ---------------- 便捷读取 ----------------

  /** 某任务的阶段定义 */
  function stagesOf(taskId: string): StageDef[] {
    return manifest.value?.stages?.[taskId] ?? []
  }

  /** 某任务某阶段的题目 */
  function itemsOf(taskId: string, stage: number): QuestionItem[] {
    return stagesOf(taskId).find((s) => s.stage === stage)?.items ?? []
  }

  /** 在 levels 里找到任务的元信息（名称 / 奖励 / 预估时长） */
  function taskMeta(taskId: string): any | null {
    for (const lv of manifest.value?.levels ?? []) {
      const hit = (lv.tasks ?? []).find((t: any) => t.id === taskId)
      if (hit) return { ...hit, level: lv.lv, levelTitle: lv.title }
    }
    return null
  }

  /** 任务所属关卡 */
  function levelOf(taskId: string): any | null {
    for (const lv of manifest.value?.levels ?? []) {
      if ((lv.tasks ?? []).some((t: any) => t.id === taskId)) return lv
    }
    return null
  }

  return {
    forbidden,
    // 状态
    manifest,
    loading,
    error, courseMissing,
    currentCourseId,
    // 方法
    load,
    setCurrentCourse,
    switchCourse,
    refresh,
    refreshWithRetry,
    clear,
    // 便捷读取
    course,
    levels,
    abilityDims,
    stats,
    taskIds,
    stagesOf, invalidate,
    itemsOf,
    taskMeta,
    levelOf,
  }
}
