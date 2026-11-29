<template>
  <router-view v-if="ready" />
  <OnboardingGuide v-if="ready" />
  <!-- 学生账号浮标：改密码 / 退出登录（课程页没有公共头部，浮标是唯一"走到哪都在"的入口） -->
  <AccountDock v-if="ready" />
  <div v-if="!ready" class="loading-screen">
    <div class="loading-spinner" />
    <span>正在连接系统...</span>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useUserStore } from '@/stores/user'
import { hasValidSession } from '@/utils/auth'
import OnboardingGuide from '@/components/OnboardingGuide.vue'
import AccountDock from '@/components/common/AccountDock.vue'


const userStore = useUserStore()
const ready = ref(false)

onMounted(async () => {
  // 只看 user_id 会把"token 已过期"当成已登录，白跑两个必然 401 的请求
  if (hasValidSession()) {
    try {
      await userStore.fetchUser()
      await userStore.fetchPrefs()
    } catch {
      userStore.logout()
    }
  }
  ready.value = true
  // 预热开发服务器到后端的 /api 连接：浏览器首次打 /api/v1 实测有约 4 秒
  // 冷连接开销，若恰好发生在用户点「知识图谱」时就会干等。放到进站后静默跑掉，
  // 之后的图谱请求全部走热连接（实测点击到出图 < 0.4 秒）。失败忽略即可。
  setTimeout(() => {
    const token = localStorage.getItem('token')
    fetch('/api/v1/courses/', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }).catch(() => {})
  }, 600)
})
</script>

<style>
.loading-screen {
  width: 100vw; height: 100vh; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 16px;
  background: #0c1322; color: #e8eef7; font-size: 14px; letter-spacing: 2px;
}
.loading-spinner {
  width: 36px; height: 36px; border: 3px solid rgba(77, 124, 255, 0.25);
  border-top-color: #4d7cff; border-radius: 50%; animation: appSpin 800ms linear infinite;
}
@keyframes appSpin { to { transform: rotate(360deg); } }
</style>
