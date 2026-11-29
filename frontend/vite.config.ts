import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'
import { templateCompilerOptions } from '@tresjs/core'

// 后端地址：默认平台后端跑在 8000。换端口时不用改代码：
//   $env:VITE_API_TARGET="http://127.0.0.1:8012"; pnpm dev
// 必须写 127.0.0.1 而不是 localhost：Windows 上 localhost 会先解析到 ::1，
// 后端只监听 IPv4，代理每次新建连接都要先吃一次失败/超时（实测首个请求慢 3~5 秒，
// 表现为"页面一直在正在连接系统…"）。
const API_TARGET = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue({ ...templateCompilerOptions })],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  /* 冷启动优化（治「快速切页卡顿甚至卡死加载不出来」）：
   *  - optimizeDeps.include：把高频依赖在启动时就预打包，避免用户切到某个
   *    新页面时 Vite 才发现依赖 → 重新预打包 → 强制整页 reload（表现为
   *    页面回到「正在连接系统...」重走一遍，像卡死）。
   *  - server.warmup：dev server 起来后后台预热高频页面的模块 transform，
   *    首次点击不再现场编译 1~6 秒（闯关页 3300 行实测最慢 6.5s）。
   *  新增大页面后记得来这里补一行预热。 */
  optimizeDeps: {
    include: ['vue', 'vue-router', 'pinia', 'axios', 'lucide-vue-next']
  },
  server: {
    warmup: {
      client: [
        'src/main.ts',
        'src/App.vue',
        'src/router/index.ts',
        'src/api/http.ts',
        'src/api/classes.ts',
        'src/api/course.ts',
        'src/api/admin.ts',
        'src/api/swarm.ts',
        'src/utils/auth.ts',
        'src/utils/markdown.ts',
        'src/composables/useCourseTheme.ts',
        'src/composables/useGraphGuidance.ts',
        'src/composables/useGraphSource.ts',
        'src/composables/useSubjectPack.ts',
        'src/components/common/FxNumber.vue',
        'src/components/ThemeSwitcher.vue',
        'src/components/challenge/StageRunner.vue',
        'src/views/AbilityAtlasView.vue',
        'src/views/BookGraphView.vue',
        'src/views/CapabilityView.vue',
        'src/views/ClassDetailView.vue',
        'src/views/ClassHomeView.vue',
        'src/views/CoursePickerView.vue',
        'src/views/FiveCAgentView.vue',
        'src/views/FiveCView.vue',
        'src/views/LeaderboardView.vue',
        'src/views/LevelStudio.vue',
        'src/views/PackPlayView.vue',
        'src/views/PortalView.vue',
        'src/views/ReviewStudio.vue',
        'src/views/RogueView.vue',
        'src/views/StatsStudio.vue',
        'src/views/StudioView.vue',
        'src/views/TeacherHome.vue',
        'src/views/TeacherLoginView.vue',
        'src/styles/motion.css',
        'src/styles/theme-sx.css',
        'src/styles/theme-duo.css'
      ]
    },
    port: 5174,
    // 编辑器/Agent 写文件时会先落一个临时目录再原子替换，chokidar 有时会
    // 抓到"正在消失的临时路径"并抛 EBUSY 把 dev server 整个搞挂；这里忽略掉。
    watch: {
      ignored: ['**/.*.tmpdir/**', '**/*.tmp', '**/.*.tmp']
    },
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/static': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/gx': {
        target: API_TARGET,
        changeOrigin: true
      }
    }
  },
  preview: {
    port: 5174,
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/static': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/gx': {
        target: API_TARGET,
        changeOrigin: true
      }
    }
  }
})