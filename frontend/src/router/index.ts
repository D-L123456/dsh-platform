import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { DEFAULT_COURSE_ID } from '@/composables/useSubjectPack'
import { hasValidSession } from '@/utils/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'Portal',
    component: () => import('@/views/PortalView.vue'),
    meta: { requiresAuth: false }
  },
  // 旧「课程主页」已下线：三列内容长短不齐、下方大片留白。
  // 进入课程直接落到能力图谱页（信息更密、含班级排名与 5C）。
  // 保留路由做永久重定向，老书签不会 404。
  {
    path: '/course/:courseId?',
    name: 'CourseHomeLegacy',
    redirect: (to) => {
      const cid = String(to.params.courseId ?? '')
      return cid ? { path: '/capability/' + cid } : { path: '/courses' }
    },
    meta: { requiresAuth: false }
  },
  // ---- 已下线的旧 3D 页面 ----
  // 这两个页面的内容（能力、思维导图、任务详情、教材）全部写死了数据库，换学科包不成立。
  // 学科通用版已覆盖同样的能力：/play（闯关）、/capability（我的能力）。
  // 保留路由做永久重定向，老书签/外部链接不会 404。
  {
    path: '/challenge/:lv/:idx',
    name: 'Challenge',
    redirect: (to) => {
      const lv = String(to.params.lv ?? '')
      const idx = String(to.params.idx ?? '')
      const task = lv && idx ? lv + '.' + idx : ''
      let courseId = DEFAULT_COURSE_ID
      try {
        courseId = localStorage.getItem('dsh_course_id') || DEFAULT_COURSE_ID
      } catch {
        /* 隐私模式 */
      }
      return { path: '/play/' + courseId, query: task ? { task } : undefined }
    },
    meta: { requiresAuth: false }
  },
  {
    path: '/knowledge/:nodeId',
    name: 'Knowledge',
    // 3D 知识图谱已下线，旧链接统一回到「我的能力」
    redirect: () => ({ path: '/capability' }),
    meta: { requiresAuth: false }
  },
  {
    path: '/leaderboard',
    name: 'Leaderboard',
    component: () => import('@/views/LeaderboardView.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/play/:courseId?',
    name: 'PackPlay',
    component: () => import('@/views/PackPlayView.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/capability/:courseId?',
    name: 'Capability',
    component: () => import('@/views/CapabilityView.vue'),
    meta: { requiresAuth: false }
  },
  {
    // 旧表单式后台已由可视化工作台取代（/studio/:courseId/*）。
    // 保留重定向而不是删路由，避免老师收藏的旧链接 404。
    path: '/admin',
    redirect: '/teacher',
  },
  {
    // 可视化建课工作台：能力图谱 / 关卡任务，替代后台那种表单式录入
    path: '/studio/:courseId',
    name: 'Studio',
    component: () => import('@/views/StudioView.vue'),
    meta: { requiresAuth: true }
  },
  {
    // 教师工作台首页：我的课程 + 新建课程（取代"进后台落在选课中心"）
    path: '/teacher',
    name: 'TeacherHome',
    component: () => import('@/views/TeacherHome.vue'),
    meta: { requiresAuth: true }
  },
  {
    // 课程设置：名称 / 能力维度 / 5C 目标（取代旧后台的表单）
    // 课程设置页已取消：能力维度=一级节点，5C 由 LLM 后置分析。
    // 保留重定向，避免旧链接 404。
    path: '/studio/:courseId/settings',
    redirect: (to) => `/studio/${to.params.courseId}`,
  },
  {
    // 阶段二：关卡与任务的可视化编排（左：教什么 / 右：练什么）
    path: '/studio/:courseId/levels',
    name: 'LevelStudio',
    component: () => import('@/views/LevelStudio.vue'),
    meta: { requiresAuth: true }
  },
  {
    // 学情数据看板（能力雷达 / 进度 / 5C / 题目质量 / 排行）
    path: '/studio/:courseId/stats',
    name: 'StatsStudio',
    component: () => import('@/views/StatsStudio.vue'),
    meta: { requiresAuth: true }
  },
  {
    // 审核中心：学生视角预览草稿题，一键放行/驳回
    path: '/studio/:courseId/review',
    name: 'ReviewStudio',
    component: () => import('@/views/ReviewStudio.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/courses',
    name: 'CoursePicker',
    component: () => import('@/views/CoursePickerView.vue'),
    meta: { requiresAuth: false }
  },
  // 兜底：未知路径回首页。没有这条时，用户手输错地址 / 点到失效老链接
  // 会看到整页空白，误以为站点挂了。必须放最后。
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    redirect: '/',
    meta: { requiresAuth: false }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

/**
 * 全局守卫：只有标了 `meta.requiresAuth: true` 的路由才会拦。
 *
 * 为什么不全站拦：`/play`、`/capability` 这些页面自己就有"未登录/未选课"的空态
 * （引导去选课中心），硬跳首页反而丢掉了引导。真正不能裸奔的是 `/admin`。
 * 判断用 `hasValidSession()`（token 存在且未过期），不是"有没有 user_id"。
 */
router.beforeEach((to) => {
  if (to.meta.requiresAuth && !hasValidSession()) {
    return { path: '/', replace: true }
  }
  return true
})


// 全站主题：由路由决定 body 色调，避免每个页面单独挂 class
router.afterEach((to) => {
  // 默认多邻国游戏闯关皮肤；想换回书页/西游主题执行
  //   localStorage.setItem('dsh_theme','book') 或 'journey' 然后刷新
  document.body.dataset.theme = localStorage.getItem('dsh_theme') || 'duo'
})

export default router