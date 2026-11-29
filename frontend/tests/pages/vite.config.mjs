import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

const r = (p) => fileURLToPath(new URL(p, import.meta.url)).replace(/\\/g, '/')

// 把 entry 打成「客户端」ESM 包给 node 跑：
//  - 用 lib 模式而不是 build.ssr，否则 SFC 会被编译成 SSR 版本（useSSRContext / v-scx），
//    在 happy-dom 里挂载会直接报错
//  - 裸模块（vue / vue-router / happy-dom）保持 external，由 node 解析
export default defineConfig({
  root: r('../..'),
  plugins: [vue()],
  resolve: {
    alias: [
      { find: /^@\/api\/course$/, replacement: r('./stub-course.ts') },
      { find: /^@\/api\/admin$/, replacement: r('./stub-admin.ts') },
      { find: /^@\/api\/enrollments$/, replacement: r('./stub-enrollments.ts') },
      { find: /^@\/api\/user$/, replacement: r('./stub-user.ts') },
      { find: /^@\//, replacement: r('../../src') + '/' },
    ],
  },
  build: {
    target: 'esnext',
    outDir: r('./dist'),
    emptyOutDir: true,
    minify: false,
    lib: { entry: r('./entry.ts'), formats: ['es'], fileName: () => 'entry.mjs' },
    rollupOptions: {
      // 本地文件（相对/绝对/别名 @/）打进包；裸模块（vue 等）保持 external。
      // 注意 external 会先拿到**未解析**的 id，所以 @/ 也必须在这里放行。
      external: (id) =>
        !(id.startsWith('.') || id.startsWith('/') || id.startsWith('@/') || /^[A-Za-z]:[\\/]/.test(id)),
      output: { format: 'es', entryFileNames: 'entry.mjs' },
    },
  },
  logLevel: 'warn',
})
