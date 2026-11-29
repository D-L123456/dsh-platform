<template>
  <div class="pt-root">
    <header class="pt-head">
      <div class="pt-brand">
        <span class="pt-mark"><GraduationCap :size="20" :stroke-width="1.9" /></span>
        <div class="pt-brand-txt">
          <div class="pt-name">课程建设与学习平台</div>
          <div class="pt-sub">能力图谱 · 闯关任务 · 5C 达成 · 学情诊断</div>
        </div>
      </div>
      <div class="pt-actions">
        <template v-if="userStore.isLoggedIn">
          <span class="pt-chip">{{ roleLabel(userStore.role) }} · {{ userStore.name }}</span>
          <button class="pt-ghost" @click="userStore.logout()">退出登录</button>
        </template>
      </div>
    </header>

    <main class="pt-main">
      <section class="pt-intro">
        <p class="pt-eyebrow">面向高校课程的一体化教学平台</p>
        <h1 class="pt-title">把知识结构、关卡任务与学情诊断<br />连成一条线</h1>
        <p class="pt-lede">
          课程按能力图谱组织关卡与任务，题目由老师在关卡任务里配置；
          你在闯关中逐级推进，能力雷达与 5C 达成度实时可见。
        </p>

        <ul class="pt-feats">
          <li v-for="f in FEATS" :key="f.title">
            <span class="pt-feat-icon"><component :is="f.icon" :size="17" :stroke-width="1.8" /></span>
            <div>
              <b>{{ f.title }}</b>
              <span>{{ f.desc }}</span>
            </div>
          </li>
        </ul>

        <p class="pt-meta">
          <span>学科包驱动</span><i />
          <span>多学科课程可选</span><i />
          <span>判分与评分可追溯</span>
        </p>
      </section>

      <aside class="pt-card">
        <div class="pt-card-head">
          <h2>学生登录</h2>
          <p>账号即学号，密码由任课教师随名单一起发放</p>
        </div>

        <div v-if="notStudentAccount" class="pt-note">
          <b>当前登录的账号（{{ userStore.name }}）不能进入学生端</b>
          <span>请点右上角「退出登录」后使用学生账号登录。</span>
        </div>

        <LoginForm
          side="student"
          :show-title="false"
          :allow-register="false"
          :switch-note="false"
          :logged-in="studentLoggedIn"
          :current-role="userStore.isLoggedIn ? userStore.role : ''"
          :current-name="userStore.name"
          @entered="onEntered"
        />

        <p class="pt-card-foot">
          本平台不开放自助注册：学生的账号由任课教师在班级名单里统一导入（账号即学号），
          登录后会直接进入你所在班级的那门课。账号或密码问题请联系任课教师。
        </p>
        <!-- 两个登录入口互相可达：原来老师只能记住 /teacher/login 才能找到教师登录 -->
        <p class="pt-switch">
          老师在这里登录 →
          <router-link class="pt-switch-link" to="/teacher/login">教师登录入口</router-link>
        </p>
      </aside>
    </main>

  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useUserStore } from '@/stores/user'
import LoginForm from '@/components/PortalLoginForm.vue'
import {
  BarChart3, GraduationCap, ListChecks, Network, Target,
} from 'lucide-vue-next'

const userStore = useUserStore()

/** 这个页面只负责学生端登录；非学生账号一律不放行，也不再指引到另一端 */
const studentLoggedIn = computed(
  () => userStore.isLoggedIn && userStore.role === 'student'
)
const notStudentAccount = computed(
  () => userStore.isLoggedIn && userStore.role !== 'student'
)

const FEATS = [
  {
    icon: Network,
    title: '能力图谱',
    desc: '知识点按能力维度归并，课程结构一眼看清，也方便对照培养方案。',
  },
  {
    icon: ListChecks,
    title: '关卡任务',
    desc: '关卡 → 任务 → 闯关三级组织，每道题挂在具体知识点上。',
  },
  {
    icon: Target,
    title: '5C 达成',
    desc: '竞赛、证书、科研、岗位等目标逐项量化，学生知道自己离目标多远。',
  },
  {
    icon: BarChart3,
    title: '学情诊断',
    desc: '班级能力、闯关进度与你的掌握情况，每闯完一关都会更新。',
  },
]

function roleLabel(role: string): string {
  return role === 'teacher' ? '教师' : '学生'
}

function onEntered(_payload: { side: string }) {
  /* 登录成功后由 LoginForm 直接跳转，这里无需额外处理 */
}
</script>

<style scoped>
/* 门户 = 平台的第一印象：左边讲清楚这是干什么的，右边给一个谁都会用的登录框。
   比原版「悬停展开登录」更符合高校场景 —— 老师不需要摸索才会登录。 */
.pt-root {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink-900);
  font-family: var(--font-sans);
}

/* ---------- 顶栏 ---------- */
.pt-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 18px clamp(20px, 5vw, 56px);
  background: var(--paper-50);
  border-bottom: 1px solid var(--paper-400);
}
.pt-brand { display: flex; align-items: center; gap: 12px; }
.pt-mark {
  width: 36px; height: 36px;
  display: grid; place-items: center;
  border-radius: var(--r-sm);
  background: var(--brand);
  color: #fff;
}
.pt-name { font-size: 16px; font-weight: 700; letter-spacing: 0.3px; }
.pt-sub { font-size: 12px; color: var(--ink-500); margin-top: 2px; }

.pt-actions { display: flex; align-items: center; gap: 10px; }
.pt-status {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--ink-500);
}
.pt-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--ok);
  box-shadow: 0 0 0 3px rgba(var(--ok-rgb), 0.16);
}
.pt-chip {
  font-size: 12px; padding: 5px 11px; border-radius: var(--r-pill);
  background: var(--brand-soft); color: var(--brand-deep); font-weight: 600;
}
.pt-ghost {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 12px; padding: 5px 12px; cursor: pointer;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700);
  font-family: inherit; text-decoration: none;
  transition: border-color var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std);
}
.pt-ghost:hover { border-color: var(--brand); color: var(--brand); }

/* ---------- 主体 ---------- */
.pt-main {
  flex: 1;
  width: 100%;
  max-width: 1120px;
  margin: 0 auto;
  padding: clamp(28px, 6vh, 64px) clamp(20px, 5vw, 40px) 40px;
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(320px, 0.9fr);
  gap: clamp(32px, 6vw, 72px);
  align-items: start;
  /* 内容不足一屏时整体垂直居中，避免页面下半截空一大片 */
  align-content: center;
}

.pt-eyebrow {
  margin: 0 0 14px;
  font-size: 12px; font-weight: 600; letter-spacing: 1.2px;
  color: var(--brand);
}
.pt-title {
  margin: 0 0 16px;
  font-size: clamp(26px, 3vw, 34px);
  line-height: 1.38;
  font-weight: 700;
  letter-spacing: 0.2px;
  color: var(--ink-900);
}
.pt-lede {
  margin: 0 0 30px;
  max-width: 34em;
  font-size: 14px; line-height: 1.85; color: var(--ink-500);
}

.pt-feats {
  list-style: none; margin: 0 0 26px; padding: 0;
  display: grid; grid-template-columns: 1fr 1fr; gap: 14px 22px;
}
.pt-feats li { display: flex; gap: 10px; align-items: flex-start; }
.pt-feat-icon {
  width: 30px; height: 30px; flex: 0 0 30px;
  display: grid; place-items: center;
  border-radius: var(--r-sm);
  background: var(--brand-soft); color: var(--brand);
}
.pt-feats b { display: block; font-size: 13.5px; font-weight: 600; margin-bottom: 3px; }
.pt-feats span { font-size: 12.5px; line-height: 1.7; color: var(--ink-500); }

.pt-meta {
  display: flex; align-items: center; gap: 10px;
  margin: 0; font-size: 12px; color: var(--ink-400);
}
.pt-meta i { width: 3px; height: 3px; border-radius: 50%; background: var(--paper-500); }

/* ---------- 登录卡 ---------- */
.pt-card {
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2);
  padding: 26px 24px 20px;
}
.pt-card-head h2 { margin: 0 0 6px; font-size: 17px; font-weight: 700; }
.pt-card-head p { margin: 0 0 18px; font-size: 12.5px; color: var(--ink-500); }

/* 非学生账号误入学生端时的提示：只说清楚原因和怎么做，不指引另一端 */
.pt-note {
  display: flex; flex-direction: column; gap: 4px;
  margin: 0 0 14px; padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--warn-soft);
  border: 1px solid rgba(var(--warn-rgb), 0.25);
}
.pt-note b { font-size: 12px; color: var(--warn); font-weight: 600; }
.pt-note span { font-size: 11.5px; color: var(--ink-500); line-height: 1.6; }
.pt-note-go {
  align-self: flex-start; margin-top: 4px;
  padding: 5px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--brand); background: var(--brand); color: #fff;
  font-family: inherit; font-size: 12px; font-weight: 600;
}

.pt-card-foot a { color: var(--brand); text-decoration: none; }
.pt-card-foot a:hover { text-decoration: underline; }
.pt-switch {
  margin: 0; padding-top: 10px; border-top: 1px dashed var(--paper-400);
  font-size: 12.5px; color: var(--ink-400); display: flex; align-items: center; gap: 6px;
}
.pt-switch-link {
  color: var(--brand-deep); font-weight: 600; text-decoration: none;
  border-bottom: 1px solid rgba(12, 133, 153, 0.4); padding-bottom: 1px;
}
.pt-switch-link:hover { color: var(--brand); }

.pt-switch {
  margin: 0; padding-top: 10px; border-top: 1px dashed var(--paper-400);
  font-size: 12.5px; color: var(--ink-400); display: flex; align-items: center; gap: 6px;
}
.pt-switch-link {
  color: var(--brand-deep); font-weight: 600; text-decoration: none;
  border-bottom: 1px solid rgba(12, 133, 153, 0.4); padding-bottom: 1px;
}
.pt-switch-link:hover { color: var(--brand); }

.pt-card-foot {
  margin: 16px 0 0;
  padding-top: 14px;
  border-top: 1px solid var(--paper-300);
  /* 11.5px 小字配 ink-400（duo 下 #afafaf，白底仅 ~2.2:1）读不清，加深一档 */
  font-size: 11.5px; color: var(--ink-500); line-height: 1.6;
}

/* ---------- 页脚 ---------- */
.pt-foot {
  display: flex; align-items: center; justify-content: center; gap: 10px;
  padding: 18px;
  border-top: 1px solid var(--paper-400);
  background: var(--paper-50);
  font-size: 12px; color: var(--ink-400);
}
.pt-foot i { width: 3px; height: 3px; border-radius: 50%; background: var(--paper-500); }

@media (max-width: 900px) {
  .pt-main { grid-template-columns: 1fr; }
  .pt-feats { grid-template-columns: 1fr; }
}
</style>
