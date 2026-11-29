<template>
  <div class="admin-view">
    <!-- 轻量 toast（自己实现，不引第三方库） -->
    <div v-if="toast" class="ad-toast" :class="toast.type">{{ toast.text }}</div>

    <!-- ================= 侧边栏 ================= -->
    <aside class="ad-side">
      <div class="ad-brand">
        <span class="ad-brand-icon">🎓</span>
        <div class="ad-brand-txt">
          <!-- 回首页放在标题行右侧（顶部第一屏），而不是侧栏最底部：
               其它页面（能力页/闯关页）的首页入口都在顶部，位置要一致 -->
          <div class="ad-brand-title">
            老师后台
            <router-link class="ad-brand-home" to="/" title="回到门户首页">← 首页</router-link>
          </div>
          <div class="ad-brand-sub">只填教学内容，不写代码</div>
        </div>
      </div>

      <label class="ad-side-label">学科包</label>
      <select class="ad-select" :value="courseId" :disabled="loading || !!error" @change="onCourseChange">
        <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name || c.id }}</option>
      </select>
      <button class="ad-btn-ghost ad-new-course-btn" :disabled="!!error" @click="openCreateDialog">
        + 新建课程
      </button>

      <!-- 一键保存：把各个页签的草稿按顺序提交，省得挨个点 -->
      <button
        v-if="dirtyCount"
        class="ad-btn ad-save-all"
        :disabled="savingAll"
        @click="saveAll"
      >
        {{ savingAll ? '保存中…' : `💾 全部保存（${dirtyCount} 处未保存）` }}
      </button>

      <nav class="ad-nav">
        <div class="ad-nav-caption">按备课顺序排列</div>
        <button
          v-for="t in TABS"
          :key="t.id"
          class="ad-nav-item"
          :class="{ active: tab === t.id }"
          :disabled="!!error"
          :title="error ? '需要老师身份才能进入' : t.hint"
          @click="switchTab(t.id)"
        >
          <span class="ad-nav-no">{{ t.seq }}</span>
          <component :is="t.icon" class="ad-nav-icon" :size="17" :stroke-width="1.75" />
          <span class="ad-nav-label">{{ t.label }}</span>
          <span v-if="t.id === 'review' && draftCount" class="ad-nav-badge">{{ draftCount }}</span>
          <span
            v-else-if="tabDirty[t.id]"
            class="ad-nav-dot"
            title="这个页签有未保存的改动"
          />
        </button>
      </nav>

      <div class="ad-side-foot">
        <router-link class="ad-link ad-link-strong" :to="`/studio/${courseId}`">🎨 可视化建课 →</router-link>
        <router-link class="ad-link" :to="`/play/${courseId}`">学生端试玩 →</router-link>
        <router-link class="ad-link" to="/courses">选课中心 →</router-link>
        <button class="ad-link ad-link-btn" :disabled="loading" @click="reloadPack">重新加载</button>
      </div>
    </aside>

    <!-- ================= 内容区 ================= -->
    <main class="ad-main">
      <div v-if="loading" class="ad-state">正在加载学科包…</div>

      <div v-else-if="error" class="ad-state ad-state-error">
        <div class="ad-state-card">
          <div class="ad-state-icon">{{ needsTeacherLogin ? '🔒' : courseMissing ? '🧭' : '⚠️' }}</div>
          <h2 class="ad-state-title">
            {{ needsTeacherLogin ? '需要老师身份' : courseMissing ? '课程已不存在' : '学科包加载失败' }}
          </h2>
          <p class="ad-state-msg">{{ error }}</p>
          <p v-if="needsTeacherLogin" class="ad-state-hint">
            老师后台的接口只对老师账号开放。请先在首页用老师账号登录，再回到这里。
          </p>
          <p v-else-if="courseMissing" class="ad-state-hint">
            你上次打开的课程已被删除或改名，已自动清除这条记录。去选课中心选一门现有课程，或在首页新建一门。
          </p>
          <div class="ad-state-actions">
            <a v-if="courseMissing" class="ad-btn" href="/courses">去选课中心 →</a>
            <button v-else class="ad-btn" @click="reloadPack">重试</button>
            <a class="ad-btn-ghost" href="/">{{ courseMissing ? '回首页' : '去登录 →' }}</a>
          </div>
        </div>
      </div>

      <div v-else-if="!pack" class="ad-state">请选择一个学科包</div>

      <template v-else>
        <!-- ============================================================
             ① 课程设置
        ============================================================= -->
        <section v-show="tab === 'course'" class="ad-panel">
          <h2 class="ad-h2">课程设置</h2>
          <p class="ad-hint">
            这里填写的内容直接写入学科包 <code>{{ courseId }}</code>，学生端无需改代码即可看到。
          </p>

          <div class="ad-grid2">
            <div class="ad-card">
              <h3 class="ad-h3">基本信息</h3>

              <div class="ad-field">
                <label class="ad-label">学科包标识 id（不可修改）</label>
                <input class="ad-input" :value="courseForm.id" disabled />
              </div>
              <div class="ad-field">
                <label class="ad-label">课程名称</label>
                <input class="ad-input" v-model="courseForm.name" placeholder="如 数据库原理与应用" />
              </div>
              <div class="ad-field">
                <label class="ad-label">专业方向</label>
                <input class="ad-input" v-model="courseForm.direction" placeholder="如 数据库开发" />
              </div>
              <div class="ad-field">
                <label class="ad-label">课程说明</label>
                <textarea class="ad-input ad-textarea" rows="4" v-model="courseForm.description"></textarea>
              </div>
              <div class="ad-field ad-field-row">
                <div>
                  <label class="ad-label">开课单位</label>
                  <input class="ad-input" v-model="courseForm.institution" />
                </div>
                <div>
                  <label class="ad-label">学期</label>
                  <input class="ad-input" v-model="courseForm.term" placeholder="如 2026 春" />
                </div>
              </div>

              <h3 class="ad-h3">主题色</h3>
              <div class="ad-theme-row">
                <label v-for="k in THEME_KEYS" :key="k" class="ad-theme-item">
                  <span class="ad-theme-name">{{ THEME_LABELS[k] }}</span>
                  <input
                    type="color"
                    class="ad-color"
                    :value="themeValue(k)"
                    @input="setTheme(k, $event)"
                  />
                  <code class="ad-theme-code">{{ themeValue(k) }}</code>
                </label>
              </div>

              <div class="ad-field">
                <label class="ad-label">标签（用英文逗号分隔）</label>
                <input class="ad-input" :value="tagText" @input="setTags" placeholder="如 数据库, SQL, 实训" />
              </div>

              <div class="ad-actions">
                <button class="ad-btn" :disabled="saving" @click="doSaveCourse">
                  {{ saving ? '保存中…' : '保存课程信息' }}
                </button>
              </div>
            </div>

            <div class="ad-card">
              <h3 class="ad-h3">学科包统计</h3>
              <div class="ad-stats">
                <div v-for="s in statCards" :key="s.label" class="ad-stat">
                  <span class="ad-stat-num">{{ s.value }}</span>
                  <span class="ad-stat-label">{{ s.label }}</span>
                </div>
              </div>

              <h3 class="ad-h3">题型分布</h3>
              <div v-if="Object.keys(pack.stats?.items_by_type || {}).length" class="ad-chips">
                <span v-for="(n, t) in pack.stats.items_by_type" :key="t" class="ad-chip">
                  {{ typeLabel(String(t)) }} · {{ n }}
                </span>
              </div>
              <p v-else class="ad-hint">暂无题目。</p>

              <h3 class="ad-h3">5C 分布</h3>
              <div v-if="Object.keys(pack.stats?.outcomes_by_category || {}).length" class="ad-chips">
                <span v-for="(n, c) in pack.stats.outcomes_by_category" :key="c" class="ad-chip">
                  {{ catMeta(String(c)).label }} · {{ n }}
                </span>
              </div>
              <p v-else class="ad-hint">暂无 5C 条目。</p>
            </div>
          </div>
        </section>

        <!-- ============================================================
             ④ 关卡与任务
        ============================================================= -->
        <section v-show="tab === 'levels'" class="ad-panel">
          <h2 class="ad-h2">关卡与任务</h2>
          <p class="ad-hint">
            关卡 = 段位（title 段位名 / goal 目标 / stars 星数 / bg 背景），任务挂在关卡下面。
            保存后学生端左侧导航立即生效。
          </p>

          <div class="ad-actions ad-actions-left">
            <button class="ad-btn-ghost" @click="addLevel">+ 新增关卡</button>
            <button class="ad-btn" :disabled="saving" @click="doSaveLevels">
              {{ saving ? '保存中…' : '保存关卡与任务' }}
            </button>
            <button class="ad-btn-ghost" @click="resetLevels">放弃改动</button>
          </div>

          <div v-for="(lv, li) in levelsDraft" :key="li" class="ad-card ad-level">
            <div class="ad-level-head">
              <span class="ad-level-badge" :style="{ background: lv.bg || 'rgba(16, 185, 129,.15)' }">
                L{{ lv.lv }}
              </span>
              <div class="ad-level-fields">
                <div class="ad-field ad-field-mini">
                  <label class="ad-label">段位名</label>
                  <input class="ad-input" v-model="lv.title" />
                </div>
                <div class="ad-field ad-field-mini">
                  <label class="ad-label">关卡序号 lv</label>
                  <input class="ad-input" type="number" v-model.number="lv.lv" />
                </div>
                <div class="ad-field ad-field-mini">
                  <label class="ad-label">星数</label>
                  <input class="ad-input" type="number" min="1" max="10" v-model.number="lv.stars" />
                </div>
              </div>
              <div class="ad-level-tools">
                <button class="ad-btn-sm" :disabled="li === 0" title="上移" @click="moveLevel(li, -1)">↑</button>
                <button
                  class="ad-btn-sm"
                  :disabled="li === levelsDraft.length - 1"
                  title="下移"
                  @click="moveLevel(li, 1)"
                >↓</button>
                <button class="ad-btn-sm ad-danger" @click="removeLevel(li)">删除关卡</button>
              </div>
            </div>

            <div class="ad-field">
              <label class="ad-label">关卡目标 goal</label>
              <textarea class="ad-input ad-textarea" rows="2" v-model="lv.goal"></textarea>
            </div>
            <div class="ad-field ad-field-row">
              <div>
                <label class="ad-label">背景 bg（CSS 渐变或图片地址）</label>
                <input class="ad-input" v-model="lv.bg" placeholder="linear-gradient(135deg,#111827,#111827)" />
              </div>
              <div>
                <label class="ad-label">关卡徽章</label>
                <BadgePicker v-model="lv.badge" />
              </div>
            </div>

            <h4 class="ad-h4">任务（{{ (lv.tasks || []).length }}）</h4>
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr>
                    <th style="width: 34px" title="拖动调整顺序"></th>
                    <th style="width: 110px">任务 id</th>
                    <th style="width: 150px">任务名</th>
                    <th>说明</th>
                    <th style="width: 90px">基础分</th>
                    <th style="width: 90px">加分</th>
                    <th style="width: 90px">预计分钟</th>
                    <th style="width: 120px">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(t, ti) in lv.tasks || []"
                    :key="ti"
                    class="ad-drag-row"
                    :class="{ dragging: dragTask && dragTask.lv === lv && dragTask.i === ti }"
                    draggable="true"
                    @dragstart="dragTaskStart(lv, ti)"
                    @dragover.prevent
                    @drop="dragTaskDrop(lv, ti)"
                    @dragend="dragTask = null"
                  >
                    <td class="ad-td-grab" title="拖动这一行可以调整任务顺序">⠿</td>
                    <td><input class="ad-input ad-input-sm" v-model="t.id" /></td>
                    <td><input class="ad-input ad-input-sm" v-model="t.name" /></td>
                    <td><input class="ad-input ad-input-sm" v-model="t.description" /></td>
                    <td><input class="ad-input ad-input-sm" type="number" v-model.number="t.reward.base" /></td>
                    <td><input class="ad-input ad-input-sm" type="number" v-model.number="t.reward.bonus" /></td>
                    <td><input class="ad-input ad-input-sm" type="number" v-model.number="t.estimate_minutes" /></td>
                    <td class="ad-td-tools">
                      <button class="ad-btn-sm" :disabled="ti === 0" @click="moveTask(lv, ti, -1)">↑</button>
                      <button
                        class="ad-btn-sm"
                        :disabled="ti === (lv.tasks || []).length - 1"
                        @click="moveTask(lv, ti, 1)"
                      >↓</button>
                      <button class="ad-btn-sm ad-danger" @click="removeTask(lv, ti)">✕</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <button class="ad-btn-ghost" @click="addTask(lv)">+ 新增任务</button>
          </div>

          <p v-if="!levelsDraft.length" class="ad-hint">还没有关卡，点「+ 新增关卡」开始。</p>
        </section>

        <!-- ============================================================
             ⑤ 题目编辑
        ============================================================= -->
        <section v-show="tab === 'items'" class="ad-panel">
          <h2 class="ad-h2">题目编辑</h2>
          <p class="ad-hint">
            出题只有三步：<b>选题型 → 填内容 → 存进阶段</b>。表单由后端 <code>editor_schema</code>
            自动生成，所以新增题型不用改前端；不想手写内容时，可以让智能体按方向先给一版建议。
          </p>

          <div class="ad-steps">
            <div class="ad-step" :class="{ on: !editing }">
              <span class="ad-step-n">1</span>
              <div>
                <b>选择题型</b>
                <i>下面的题型画廊里点一张卡片</i>
              </div>
            </div>
            <div class="ad-step" :class="{ on: !!editing }">
              <span class="ad-step-n">2</span>
              <div>
                <b>填写内容</b>
                <i>题干、选项、答案都由 Schema 生成</i>
              </div>
            </div>
            <div class="ad-step" :class="{ on: gen.items.length > 0 }">
              <span class="ad-step-n">3</span>
              <div>
                <b>让 AI 推荐</b>
                <i>给个方向生成候选，逐题审核后入库</i>
              </div>
            </div>
          </div>

          <div class="ad-toolbar">
            <label class="ad-label">任务</label>
            <select class="ad-select" v-model="selectedTaskId">
              <option v-for="t in packTasks" :key="t.id" :value="t.id">
                {{ t.id }} · {{ t.name }}
              </option>
            </select>
            <button class="ad-btn-ghost" @click="openTypePicker">+ 新增题目</button>
            <button class="ad-btn-ghost" @click="addStage">+ 新增阶段</button>
            <button class="ad-btn" :disabled="saving" @click="doSaveStages">
              {{ saving ? '保存中…' : '保存阶段结构' }}
            </button>
          </div>

          <div v-if="!selectedTaskId" class="ad-hint">请先选择一个任务。</div>

          <template v-else>
            <div class="ad-stage-tabs">
              <button
                v-for="s in stageTabs"
                :key="s.stage"
                class="ad-stage-tab"
                :class="{ active: s.stage === activeStage }"
                @click="activeStage = s.stage"
              >
                阶段 {{ s.stage + 1 }}
                <span class="ad-stage-count">{{ (s.items || []).length }}</span>
              </button>
            </div>

            <div v-if="currentStage" class="ad-card">
              <div class="ad-field ad-field-row">
                <div>
                  <label class="ad-label">阶段标题</label>
                  <input class="ad-input" v-model="currentStage.title" />
                </div>
                <div>
                  <label class="ad-label">阶段说明</label>
                  <input class="ad-input" v-model="currentStage.description" />
                </div>
                <div class="ad-stage-del">
                  <button class="ad-btn-sm ad-danger" @click="removeStage(currentStage.stage)">删除阶段</button>
                </div>
              </div>
            </div>

            <div class="ad-item-list">
              <div
                v-for="(it, ii) in currentItems"
                :key="it.id"
                class="ad-item-card"
                :class="{
                  active: editing && editing.mode === 'edit' && editing.itemId === it.id,
                  dragging: dragItem === ii,
                }"
                draggable="true"
                @dragstart="dragItemStart(ii)"
                @dragover.prevent
                @drop="dragItemDrop(ii)"
                @dragend="dragItem = -1"
              >
                <span class="ad-item-grab" title="拖动可以调整题目顺序">⠿</span>
                <div class="ad-item-main">
                  <div class="ad-item-title">{{ it.title || '（未命名题目）' }}</div>
                  <div class="ad-item-meta">
                    <span class="ad-chip">{{ typeLabel(it.type) }}</span>
                    <span v-if="it.draft" class="ad-chip ad-chip-draft">草稿</span>
                    <span class="ad-chip">{{ it.points ?? 100 }} 分</span>
                    <code class="ad-item-id">{{ it.id }}</code>
                  </div>
                </div>
                <div class="ad-item-tools">
                  <span v-if="it.deleted" class="ad-chip ad-chip-dead" title="已删除：学生看不到、不判分，历史作答仍保留">已删除</span>
                  <span v-else-if="it.draft" class="ad-chip ad-chip-draft" title="草稿：学生看不到、不判分、也不参与通关判定">草稿</span>
                  <button class="ad-btn-sm" @click="editExisting(it)">编辑</button>
                  <button v-if="it.deleted" class="ad-btn-sm" @click="restoreItem(it)">恢复</button>
                  <template v-else>
                    <button class="ad-btn-sm" @click="toggleDraft(it)">{{ it.draft ? '发布' : '转草稿' }}</button>
                    <button class="ad-btn-sm ad-danger" @click="removeItem(it)">删除</button>
                  </template>
                </div>
              </div>
              <p v-if="!currentItems.length" class="ad-hint">该阶段暂无题目。</p>
            </div>

            <!-- ---------- 题型选择器 ---------- -->
            <div v-if="typePickerOpen || !editing" class="ad-card ad-gallery">
              <div class="ad-card-head">
                <h3 class="ad-h3">选择题型（{{ qtypes.length }} 种）</h3>
                <span class="ad-hint">点卡片即开始出题，内容留空也行 —— 先搭骨架再让 AI 补</span>
              </div>
              <div v-for="g in groupedTypes" :key="g.key" class="ad-type-group">
                <div class="ad-type-group-title">{{ g.label }}</div>
                <div class="ad-type-grid">
                  <button v-for="ty in g.types" :key="ty.id" class="ad-type-btn" @click="startNewItem(ty)">
                    <span class="ad-type-icon">{{ ty.icon }}</span>
                    <span class="ad-type-label">{{ ty.label }}</span>
                    <span class="ad-type-desc">{{ ty.description }}</span>
                  </button>
                </div>
              </div>
              <p v-if="!groupedTypes.length" class="ad-hint">题型清单为空，请检查后端 /question-types/ 接口。</p>
            </div>

            <!-- ---------- 出题编辑器 ---------- -->
            <div v-if="editing" class="ad-editor">
              <div class="ad-card ad-editor-form">
                <div class="ad-card-head">
                  <h3 class="ad-h3">
                    {{ editing.mode === 'new' ? '新增题目' : '编辑题目' }} · {{ typeLabel(editing.typeId) }}
                  </h3>
                  <button class="ad-btn-sm" @click="closeEditor">关闭</button>
                </div>

                <div class="ad-field ad-field-row">
                  <div>
                    <label class="ad-label">题目 id</label>
                    <input class="ad-input" v-model="editing.itemId" :disabled="editing.mode === 'edit'" />
                  </div>
                  <div>
                    <label class="ad-label">标题</label>
                    <input class="ad-input" v-model="editing.title" />
                  </div>
                  <div class="ad-field-tiny">
                    <label class="ad-label">分值</label>
                    <input class="ad-input" type="number" v-model.number="editing.points" />
                  </div>
                </div>

                <div class="ad-field">
                  <label class="ad-label">所属阶段</label>
                  <select
                    class="ad-select"
                    v-model.number="editing.stage"
                    @change="syncStageFromEditor"
                  >
                    <option v-for="s in stageTabs" :key="s.stage" :value="s.stage">
                      阶段 {{ s.stage + 1 }} · {{ s.title || '未命名' }}
                    </option>
                  </select>
                </div>

                <h4 class="ad-h4">题目内容（由题型 Schema 自动生成）</h4>
                <SchemaForm
                  v-if="editingSchema"
                  :key="editing.typeId"
                  :schema="editingSchema"
                  v-model="editing.payload"
                />
                <p v-else class="ad-hint">该题型未提供 editor_schema。</p>

                <div class="ad-actions ad-actions-left" style="flex-wrap: wrap; gap: 10px">
                  <button class="ad-btn" :disabled="saving" @click="commitEdit">
                    {{ saving ? '保存中…' : editing.mode === 'new' ? '✅ 保存并发布（学生立即可见）' : '✅ 保存并发布（学生立即可见）' }}
                  </button>
                  <span class="ad-hint">
                    手动新增/编辑的题**直接发布**，不进「草稿待审」；
                    想先压着审，保存后在题目卡上点「转草稿」再「保存」。
                  </span>
                </div>
              </div>

              <div class="ad-card ad-editor-preview">
                <div class="ad-card-head">
                  <h3 class="ad-h3">试答预览</h3>
                  <button class="ad-btn-ghost" :disabled="previewing" @click="runPreview">
                    {{ previewing ? '判分中…' : '手动判分' }}
                  </button>
                </div>
                <p class="ad-hint">右侧实时预览：切换题型 / 编辑内容 / 试答都会自动刷新判分（不落盘）。</p>

                <component
                  v-if="previewRenderer && previewItem"
                  :is="previewRenderer"
                  v-model="previewAnswer"
                  :item="previewItem"
                  :verdict="previewVerdict"
                />
                <p v-else class="ad-hint">未注册的题型「{{ editing.typeId }}」，无法预览。</p>

                <div v-if="previewVerdict" class="ad-verdict" :class="previewVerdict.correct ? 'ok' : 'bad'">
                  <div class="ad-verdict-head">
                    {{ previewVerdict.correct ? '✔ 判为正确' : '✘ 判为错误' }} · 得分
                    {{ previewVerdict.score }} / 100
                  </div>
                  <div v-if="previewVerdict.feedback" class="ad-verdict-line">
                    {{ previewVerdict.feedback }}
                  </div>
                </div>
              </div>
            </div>

            <!-- ---------- 智能体出题 ---------- -->
            <div class="ad-card ad-ai">
              <div class="ad-card-head">
                <div>
                  <h3 class="ad-h3">🤖 智能体出题（可选）</h3>
                  <p class="ad-hint ad-ai-hint">
                    给个方向就行：智能体会按所选题型与知识点出一版候选，
                    <b>你逐题审核、改完再入库</b> —— 不会直接写进学科包。
                  </p>
                </div>
                <button class="ad-btn" :disabled="gen.loading" @click="runGenerate">
                  {{ gen.loading ? '生成中…' : '生成建议题目 →' }}
                </button>
              </div>
              <div class="ad-field-row">
                <div>
                  <label class="ad-label">知识点</label>
                  <input class="ad-input" v-model="gen.knowledgePoint" placeholder="留空则用任务名" />
                </div>
                <div>
                  <label class="ad-label">题型</label>
                  <select class="ad-select" v-model="gen.typeId">
                    <option v-for="ty in qtypes" :key="ty.id" :value="ty.id">{{ ty.icon }} {{ ty.label }}</option>
                  </select>
                </div>
                <div class="ad-field-tiny">
                  <label class="ad-label">数量</label>
                  <input class="ad-input" type="number" min="1" max="10" v-model.number="gen.count" />
                </div>
                <div class="ad-field-tiny">
                  <label class="ad-label">难度</label>
                  <input class="ad-input" type="number" min="1" max="5" v-model.number="gen.difficulty" />
                </div>
                <div>
                  <label class="ad-label">额外提示</label>
                  <input class="ad-input" v-model="gen.extraHint" placeholder="如 结合银行业务场景" />
                </div>
              </div>
            </div>
          </template>
        </section>

        <!-- ============================================================
             ③ 能力维度
        ============================================================= -->
        <section v-show="tab === 'ability'" class="ad-panel">
          <h2 class="ad-h2">能力维度</h2>
          <p class="ad-hint">
            维度 id 必须是纯 ascii（如 logic / model）；中文名放 name。删除维度时后端会自动清理引用。
          </p>

          <div class="ad-card">
            <div class="ad-card-head">
              <h3 class="ad-h3">维度定义</h3>
              <div class="ad-actions-inline">
                <button class="ad-btn-ghost" @click="addDim">+ 新增维度</button>
                <button class="ad-btn" :disabled="saving" @click="doSaveDims">
                  {{ saving ? '保存中…' : '保存维度' }}
                </button>
              </div>
            </div>
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr>
                    <th style="width: 140px">id（ascii）</th>
                    <th style="width: 160px">中文名</th>
                    <th>描述（达到高分的表现）</th>
                    <th style="width: 90px">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(d, i) in dimsDraft" :key="i">
                    <td>
                      <input
                        class="ad-input ad-input-sm"
                        v-model="d.id"
                        :disabled="!!d.generated_by && false"
                        placeholder="logic"
                      />
                    </td>
                    <td><input class="ad-input ad-input-sm" v-model="d.name" placeholder="逻辑推理" /></td>
                    <td><input class="ad-input ad-input-sm" v-model="d.desc" /></td>
                    <td>
                      <button class="ad-btn-sm ad-danger" @click="removeDim(i)">删除</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="!dimsDraft.length" class="ad-hint">还没有能力维度，可点「让智能体重新拆分维度」。</p>
          </div>

          <div class="ad-card">
            <div class="ad-card-head">
              <h3 class="ad-h3">任务 × 能力权重矩阵</h3>
              <div class="ad-actions-inline">
                <button class="ad-btn" :disabled="saving" @click="doSaveMatrix">
                  {{ saving ? '保存中…' : '保存权重矩阵' }}
                </button>
              </div>
            </div>
            <p class="ad-hint">每行权重和应接近 1；不归一化时会高亮提示，后端保存时会自动归一化。</p>
            <div v-if="dimsDraft.length && packTasks.length" class="ad-table-wrap">
              <table class="ad-table ad-matrix">
                <thead>
                  <tr>
                    <th class="ad-matrix-task">任务</th>
                    <th v-for="d in dimsDraft" :key="d.id">{{ d.name || d.id }}</th>
                    <th class="ad-matrix-sum">权重和</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="t in packTasks" :key="t.id">
                    <td class="ad-matrix-task">{{ t.id }} · {{ t.name }}</td>
                    <td v-for="d in dimsDraft" :key="d.id">
                      <input
                        class="ad-input ad-input-num"
                        type="number"
                        step="0.05"
                        min="0"
                        max="1"
                        :value="matrixValue(t.id, d.id)"
                        @input="setMatrix(t.id, d.id, $event)"
                      />
                    </td>
                    <td class="ad-matrix-sum" :class="rowSumClass(t.id)">
                      {{ rowSum(t.id).toFixed(2) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-else class="ad-hint">请先定义能力维度与任务。</p>
          </div>

          <div class="ad-card">
            <div class="ad-card-head">
              <h3 class="ad-h3">🤖 让智能体重新拆分维度</h3>
              <div class="ad-actions-inline">
                <label class="ad-label">维度上限</label>
                <input class="ad-input ad-input-num" type="number" min="3" max="12" v-model.number="split.maxDims" />
                <button class="ad-btn-ghost" :disabled="split.loading" @click="runSplit">
                  {{ split.loading ? '智能体思考中…' : '生成建议' }}
                </button>
              </div>
            </div>
            <p class="ad-hint">
              先看建议稿（不落盘），确认无误后再写入。注意：apply 会「整体替换」现有维度与权重矩阵。
            </p>
          </div>
        </section>

        <!-- ============================================================
             ⑦ 5C 审核
        ============================================================= -->
        <section v-show="tab === 'outcomes'" class="ad-panel">
          <h2 class="ad-h2">5C 审核</h2>
          <p class="ad-hint">
            智能体产出的条目必须带来源链接与置信度；老师审核通过后才会进入学生端解锁体系。
          </p>

          <div class="ad-cat-tabs">
            <button
              v-for="c in catKeys"
              :key="c"
              class="ad-cat-tab"
              :class="{ active: activeCat === c }"
              @click="activeCat = c"
            >
              <span>{{ catMeta(c).icon }}</span>
              <span>{{ catMeta(c).label }}</span>
              <span class="ad-cat-count">{{ outcomesOfCat(c).length }}</span>
            </button>
          </div>

          <div class="ad-actions ad-actions-left">
            <button class="ad-btn-ghost" @click="addOutcome">+ 新增条目</button>
            <button class="ad-btn" :disabled="saving" @click="doSaveOutcomes">
              {{ saving ? '保存中…' : '保存 5C 目标库' }}
            </button>
            <span class="ad-spacer"></span>
            <button class="ad-btn-ghost" :disabled="research.loading" @click="openImport">
              导入 5C JSON
            </button>
            <button class="ad-btn-ghost" :disabled="research.loading" @click="runResearch">
              {{ research.loading ? '联网探查中…' : '联网探查 5C' }}
            </button>
          </div>

          <div v-for="(o, idx) in outcomesOfCat(activeCat)" :key="o.id || idx" class="ad-card ad-outcome">
            <div class="ad-card-head">
              <div class="ad-outcome-title">
                <input class="ad-input" v-model="o.title" placeholder="条目名称" />
              </div>
              <div class="ad-actions-inline">
                <span class="ad-conf" :class="confClass(outcomeConfidence(o))">
                  置信度 {{ outcomeConfidence(o) }}
                </span>
                <button class="ad-btn-sm ad-danger" @click="removeOutcome(o)">删除</button>
              </div>
            </div>

            <div class="ad-field-row">
              <div class="ad-field-tiny">
                <label class="ad-label">id</label>
                <input class="ad-input ad-input-sm" v-model="o.id" />
              </div>
              <div>
                <label class="ad-label">级别 / 颁发机构 / 学分等（meta）</label>
                <input class="ad-input ad-input-sm" v-model="o.meta" />
              </div>
            </div>
            <div class="ad-field">
              <label class="ad-label">说明</label>
              <textarea class="ad-input ad-textarea" rows="2" v-model="o.desc"></textarea>
            </div>

            <h4 class="ad-h4">能力门槛 requirements（0-100，留空 = 不要求）</h4>
            <div class="ad-grid-dims">
              <label v-for="d in dimsDraft" :key="d.id" class="ad-dim-cell">
                <span class="ad-dim-name">{{ d.name || d.id }}</span>
                <input
                  class="ad-input ad-input-num"
                  type="number"
                  min="0"
                  max="100"
                  :value="o.requirements[d.id] ?? ''"
                  @input="setReq(o, d.id, $event)"
                />
              </label>
            </div>

            <h4 class="ad-h4">权重 weights（0.05-3.0）</h4>
            <div class="ad-grid-dims">
              <label v-for="d in dimsDraft" :key="d.id" class="ad-dim-cell">
                <span class="ad-dim-name">{{ d.name || d.id }}</span>
                <input
                  class="ad-input ad-input-num"
                  type="number"
                  step="0.1"
                  min="0.05"
                  max="3"
                  :value="o.weights[d.id] ?? ''"
                  @input="setWeight(o, d.id, $event)"
                />
              </label>
            </div>

            <h4 class="ad-h4">溯源 provenance</h4>
            <div class="ad-prov">
              <div class="ad-prov-urls">
                <template v-if="outcomeUrls(o).length">
                  <a
                    v-for="(u, ui) in outcomeUrls(o)"
                    :key="ui"
                    class="ad-link-out"
                    :href="u"
                    target="_blank"
                    rel="noopener noreferrer"
                  >{{ u }}</a>
                </template>
                <span v-else class="ad-hint">无来源链接（人工填写条目可忽略）。</span>
              </div>
              <div v-if="o.provenance?.evidence" class="ad-prov-evidence">
                证据：{{ o.provenance?.evidence }}
              </div>
              <div v-if="o.provenance?.researched_at" class="ad-prov-date">
                调研日期：{{ o.provenance?.researched_at }}
              </div>
            </div>
          </div>

          <p v-if="!outcomesOfCat(activeCat).length" class="ad-hint">该类别暂无条目。</p>

          <div class="ad-card">
            <div class="ad-card-head">
              <h3 class="ad-h3">分类元数据</h3>
              <button class="ad-btn" :disabled="saving" @click="doSaveCategories">保存分类</button>
            </div>
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr>
                    <th style="width: 120px">类别</th>
                    <th style="width: 140px">显示名</th>
                    <th style="width: 90px">图标</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="c in catKeys" :key="c">
                    <td><code>{{ c }}</code></td>
                    <td><input class="ad-input ad-input-sm" v-model="categoriesDraft[c].label" /></td>
                    <td><input class="ad-input ad-input-sm" v-model="categoriesDraft[c].icon" /></td>
                    <td><input class="ad-input ad-input-sm" v-model="categoriesDraft[c].desc" /></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <!-- ============================================================
             ⑧ 学情总览
        ============================================================= -->
        <section v-show="tab === 'gradebook'" class="ad-panel">
          <h2 class="ad-h2">学情总览</h2>
          <div class="ad-actions ad-actions-left">
            <!-- 按班级筛选：老师带的班；不选 = 全量 -->
            <!-- nowrap：两个字 + 下拉被压缩时不能把「班级」挤成竖排 -->
            <label class="ad-hint" style="display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; flex: 0 0 auto">
              班级
              <select
                class="ad-input ad-select-sm"
                :value="gradebookClassId"
                @change="onGradebookClassChange"
              >
                <option value="">全部学生</option>
                <option v-for="c in myClasses" :key="c.id" :value="String(c.id)">
                  {{ c.name }}（{{ c.member_count }} 人）
                </option>
              </select>
            </label>
            <span v-if="!myClasses.length" class="ad-hint">
              （你还没有班级 —— 去「选课中心 → 我的班级」创建班级，把班级码发给学生，学生输码即可进班，这里就能按班筛选）
            </span>

            <button class="ad-btn-ghost" :disabled="gradebook.loading" @click="loadGradebook">
              {{ gradebook.loading ? '加载中…' : '刷新学情' }}
            </button>
            <span v-if="gradebook.data" class="ad-hint">
              共 {{ gradebook.data.students?.length ?? 0 }} 名学生 / 任务总数
              {{ gradebook.data.tasks_total ?? '—' }}
            </span>
          </div>

          <!-- 教学闭环：错得最多的题 → 一键出同知识点的变式题（进待审队列，老师再审） -->
          <div class="ad-card">
            <div class="ad-card-head">
              <h3 class="ad-h3">难点题（最后仍没做对）</h3>
              <span class="ad-hint">
                按"错的人数"排序；点「生成变式题」会带着这道题的知识点与题型去出题，
                候选进右侧抽屉，审完「先存草稿」或「直接发布」
              </span>
            </div>
            <div v-if="hard.loading" class="ad-hint">加载中…</div>
            <div v-else-if="!(hard.items || []).length" class="ad-hint">
              还没有足够的作答记录（学生做过几道题之后这里才有数据）。
              {{ hard.reason || '' }}
            </div>
            <div v-else>
              <div v-for="h in hard.items || []" :key="h.item_id" class="ad-hard-row">
                <div class="ad-hard-main">
                  <div class="ad-hard-title">
                    <b>{{ h.title || h.item_id }}</b>
                    <span class="ad-chip">{{ typeLabel(h.type) }}</span>
                    <span class="ad-chip" :class="{ 'ad-chip-draft': h.wrong_rate >= 0.5 }">
                      正确率 {{ Math.round((1 - h.wrong_rate) * 100) }}%
                    </span>
                    <span class="ad-chip">{{ h.wrong }}/{{ h.attempts }} 人没做对</span>
                    <span class="ad-chip">均分 {{ h.avg_score }}</span>
                  </div>
                  <div class="ad-draft-meta">
                    {{ h.task_id }} · 阶段 {{ h.stage + 1 }} ·
                    知识点：{{ (h.node_names || []).join('、') || '（该任务没绑知识点）' }}
                  </div>
                  <p class="ad-draft-stem">{{ h.stem || '（无题干摘要）' }}</p>
                </div>
                <div class="ad-item-tools">
                  <button class="ad-btn-sm" @click="variantOf(h)"
                          title="用这道题的知识点出同题型的变式题">
                    生成变式题
                  </button>
                  <button class="ad-btn-sm" @click="jumpToItem(h)">看原题</button>
                </div>
              </div>
            </div>
          </div>

          <div v-if="gradebook.loading" class="ad-state">正在读取学情…</div>

          <div v-else-if="gradebook.data && gradebook.data.available === false" class="ad-state ad-state-error">
            <p class="ad-state-msg">学情数据不可用：{{ gradebook.data.reason || '未知原因' }}</p>
          </div>

          <div v-else-if="gradebook.data" class="ad-card">
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr>
                    <th style="width: 70px">排名</th>
                    <th style="width: 180px">学生</th>
                    <th style="width: 110px">平均分</th>
                    <th style="width: 130px">完成任务数</th>
                    <th>进度</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(s, i) in gradebook.data.students" :key="s.user_id">
                    <td>{{ i + 1 }}</td>
                    <td>{{ s.name }}<span class="ad-dim-name"> #{{ s.user_id }}</span></td>
                    <td class="ad-score">{{ s.avg_score }}</td>
                    <td>{{ s.tasks_completed }}</td>
                    <td>
                      <div class="ad-bar">
                        <div class="ad-bar-fill" :style="{ width: Math.min(100, s.progress_percent) + '%' }"></div>
                      </div>
                      <span class="ad-dim-name">{{ s.progress_percent }}%</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="!gradebook.data.students?.length" class="ad-hint">暂无学生作答记录。</p>
          </div>

          <p v-else class="ad-hint">点「刷新学情」读取学情数据。</p>
        </section>

        <!-- ============================================================
             ② 知识库导入（教材/资料 → 知识点 → 挂资源）
        ============================================================= -->
        <section v-show="tab === 'textbook'" class="ad-panel">
          <h2 class="ad-h2">知识库</h2>
          <p class="ad-hint">
            知识库 = <b>知识点</b> + 挂在知识点上的<b>教材资源</b>，它是后面切关卡、出题的底料。
            知识点有两种来源：下方手动添加，或上传教材文件自动划分（「章 → 节」两层结构，
            ID 用数字编排：章是 1、2、3，节是 1.1、1.2）。有知识点之后，才能在「知识点资源」里挂 PPT / 视频 / 文档。
          </p>

          <!-- 路径一：手动添加知识点 -->
          <div class="ad-card">
            <h3 class="ad-h3">手动添加知识点</h3>
            <div class="ad-actions ad-actions-left" style="flex-wrap: wrap">
              <input
                v-model="newNodeName"
                class="ad-input"
                placeholder="知识点名称，如「组成细胞的元素」"
                style="max-width: 240px"
                @keyup.enter="doAddNode"
              />
              <select v-model="newNodeParent" class="ad-input" style="max-width: 220px">
                <option value="">顶层（章级）</option>
                <option v-for="n in knowledgeTree" :key="n.id" :value="n.id">
                  {{ '　'.repeat(n.__depth) }}{{ n.id }} {{ n.name }}
                </option>
              </select>
              <input
                v-model.number="newNodeChapter"
                type="number"
                class="ad-input"
                placeholder="章（可空）"
                style="max-width: 100px"
              />
              <input
                v-model="newNodeDesc"
                class="ad-input"
                placeholder="描述（可空）"
                style="max-width: 280px"
              />
              <button class="ad-btn" :disabled="!newNodeName.trim() || nodeAdding" @click="doAddNode">
                {{ nodeAdding ? '添加中…' : '+ 添加' }}
              </button>
            </div>
            <p class="ad-hint" style="margin-top: 6px">选了父知识点时，新点作为它的子节点（ID 编排成 父ID.序号）。</p>
            <p v-if="nodeError" class="ad-textbook-error">{{ nodeError }}</p>

            <div v-if="knowledgeNodes.length" class="ad-table-wrap" style="margin-top: 10px">
              <table class="ad-table">
                <thead>
                  <tr><th style="width:70px">ID</th><th>名称</th><th style="width:60px">章</th><th style="width:90px">教材资源</th><th style="width:70px"></th></tr>
                </thead>
                <tbody>
                  <tr v-for="n in knowledgeTree" :key="n.id" :class="{ 'ad-node-child': n.__depth > 0 }">
                    <td><span class="ad-chip">{{ n.id }}</span></td>
                    <td>
                      <span class="ad-node-name" :style="{ paddingLeft: n.__depth * 18 + 'px' }">
                        <span v-if="n.__depth > 0" class="ad-node-branch">└</span>
                        <b v-if="n.__depth === 0 && n.__children > 0">{{ n.name }}</b>
                        <template v-else>{{ n.name }}</template>
                      </span>
                      <span v-if="n.description" class="ad-dim" style="margin-left: 6px">{{ n.description.slice(0, 30) }}</span>
                    </td>
                    <td>{{ n.chapter ?? '—' }}</td>
                    <td>{{ (n.resources || []).length }} 条</td>
                    <td>
                      <button class="ad-btn-sm ad-danger" :disabled="nodeDeleting === n.id" @click="doDeleteNode(n)">
                        {{ nodeDeleting === n.id ? '删除中…' : '删除' }}
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-else class="ad-hint" style="margin-top: 10px">还没有知识点：手动添加，或在下方上传教材自动划分。</p>
          </div>

          <!-- 路径二：上传教材，自动解析 + 划分 + 挂资源 -->
          <div class="ad-card">
            <h3 class="ad-h3">导入教材（自动划分知识点）</h3>
            <div class="ad-field">
              <input
                ref="textbookFileInput"
                type="file"
                accept=".md,.markdown,.txt,.docx,.pdf"
                class="ad-input"
                @change="onTextbookFileChange"
              />
              <p class="ad-hint">上传后自动完成：解析章节 → 建「章 → 节」两层知识点（数字 ID，已存在的直接复用）→ 教材小节挂为知识点资源</p>
            </div>
            <div class="ad-field">
              <label class="ad-label">知识点划分方式</label>
              <select v-model="textbookDivideMode" class="ad-select">
                <option value="auto">自动（规则优先，覆盖不足时才用智能体）</option>
                <option value="ai">智能体划分（LLM 语义判断，慢约 20 秒）</option>
                <option value="rule">仅规则（标题匹配，不调用模型）</option>
              </select>
              <p class="ad-hint">
                教材章节名和知识点名对得上时选「自动」最快；章节名不规范（如「第一节 概念梳理」）或想重建结构时选「智能体划分」。
              </p>
            </div>
            <div class="ad-field">
              <label class="ad-label">
                <input type="checkbox" v-model="textbookReplace" /> 替换模式（清掉旧教材资源再导入，取消勾选则追加）
              </label>
            </div>
            <button class="ad-btn" :disabled="!textbookFile || textbookUploading" @click="doUploadTextbook">
              {{ textbookUploading ? '上传解析中…' : '📤 上传并自动划分' }}
            </button>
            <p v-if="textbookError" class="ad-textbook-error">{{ textbookError }}</p>
          </div>

          <!-- 知识图谱内容：给单个知识点挂 PPT / 视频 / 文档 -->
          <div class="ad-card">
            <h3 class="ad-h3">知识点资源（PPT / 视频 / 文档 / 链接）</h3>
            <p class="ad-hint">
              这里挂的资源会直接出现在学生端知识图谱的详情面板里（「知识点 / 视频 / PPT / 练习题」四块）。
              上传教材文件是批量导入，这里是**逐点精修**。
            </p>
            <div class="ad-field">
              <label class="ad-label">选择知识点</label>
              <select class="ad-input" :value="resNodeId" @change="onResNodeChange">
                <option value="">— 请选择 —</option>
                <option v-for="n in knowledgeTree" :key="n.id" :value="n.id">
                  {{ '　'.repeat(n.__depth) }}{{ n.id }} {{ n.name }}
                </option>
              </select>
            </div>

            <div v-if="resNodeId">
              <div v-if="!resDraft.length" class="ad-hint">这个知识点还没有挂任何资源。</div>
              <div v-else class="ad-table-wrap">
                <table class="ad-table">
                  <thead>
                    <tr><th style="width:90px">类型</th><th>标题</th><th>链接</th><th style="width:70px"></th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="(r, i) in resDraft" :key="i">
                      <td><span class="ad-chip">{{ r.type }}</span></td>
                      <td><input class="ad-input" v-model="r.title" /></td>
                      <td><input class="ad-input" v-model="r.url" placeholder="https://… 或 /api/v1/courses/…" /></td>
                      <td><button class="ad-btn-sm ad-danger" @click="resDraft.splice(i, 1)">删除</button></td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div class="ad-actions ad-actions-left" style="margin-top: 10px">
                <select v-model="resNewType" class="ad-input" style="max-width: 120px">
                  <option value="video">视频</option>
                  <option value="ppt">PPT</option>
                  <option value="doc">文档</option>
                  <option value="link">链接</option>
                  <option value="exercise">练习</option>
                </select>
                <input v-model="resNewTitle" class="ad-input" placeholder="标题，如「第3章 数据类型」" style="max-width: 240px" />
                <input v-model="resNewUrl" class="ad-input" placeholder="链接" />
                <button class="ad-btn-ghost" @click="addNodeResource">+ 添加</button>
                <button class="ad-btn" :disabled="resSaving" @click="saveNodeResourcesNow">
                  {{ resSaving ? '保存中…' : '保存资源' }}
                </button>
              </div>
              <div class="ad-actions ad-actions-left" style="margin-top: 8px">
                <button class="ad-btn-ghost" :disabled="resUploading" @click="resFileInput?.click()">
                  {{ resUploading ? '上传中…' : '⬆ 上传文件（PPT / 视频 / 文档）' }}
                </button>
                <span class="ad-hint">选本地文件直接上传，类型和标题自动填好，可编辑；「保存资源」后生效</span>
                <input ref="resFileInput" type="file" hidden @change="onResFileChange" />
              </div>
            </div>
          </div>

          <div v-if="textbookResult" class="ad-card">
            <h3 class="ad-h3">导入结果</h3>
            <div class="ad-grid2">
              <div><b>{{ textbookResult.sections_count }}</b> 个章节</div>
              <div><b>{{ textbookResult.nodes_created }}</b> 个知识点新建</div>
              <div><b>{{ textbookResult.nodes_reused }}</b> 个知识点复用</div>
              <div><b>{{ textbookResult.resources_added }}</b> 条教材资源挂载</div>
              <div v-if="textbookResult.unassigned_count"><b>{{ textbookResult.unassigned_count }}</b> 个小节未归属</div>
            </div>
            <details class="ad-textbook-preview">
              <summary class="ad-h3">章节预览（前 {{ textbookResult.sections_preview?.length }} 节）</summary>
              <ul class="ad-textbook-list">
                <li v-for="s in textbookResult.sections_preview" :key="s.id">
                  <b v-if="s.chapter">{{ s.chapter }} · </b>{{ s.title }}
                  <i class="ad-dim">{{ s.excerpt }}</i>
                </li>
              </ul>
            </details>
          </div>
        </section>

        <!-- ============================================================
             ⑥ 草稿待审（AI 出题 → 逐题审核 → 发布，审核必须有人）
        ============================================================= -->
        <section v-show="tab === 'review'" class="ad-panel">
          <h2 class="ad-h2">草稿待审</h2>
          <p class="ad-hint">
            智能体批量出的题先进这里：<b>学生看不到、不判分、也不影响通关</b>。
            逐题核对答案与解析后点「通过」才会发布；拿不准的直接删。
          </p>
          <div class="ad-actions ad-actions-left">
            <button class="ad-btn-ghost" :disabled="saving" @click="reloadDrafts">刷新队列</button>
            <button class="ad-btn" :disabled="saving || !draftCount" @click="approveAllDrafts()">
              全部通过（{{ draftCount }}）
            </button>
            <span class="ad-hint">待审 {{ draftCount }} 道</span>
          </div>

          <div v-if="draftCount" class="ad-card">
            <div v-for="h in draftHits" :key="h.item.id" class="ad-draft-row">
              <div class="ad-draft-main">
                <div class="ad-draft-title">
                  <span class="ad-chip ad-chip-draft">草稿</span>
                  <b>{{ h.item.title || h.item.id }}</b>
                  <span class="ad-chip">{{ typeLabel(h.item.type) }}</span>
                  <span class="ad-chip">{{ h.item.points ?? 100 }} 分</span>
                  <span v-if="h.item.generated_by" class="ad-chip ad-chip-prov"
                        title="AI 产出必须留痕：老师改过的题会带 +teacher-fix">
                    {{ h.item.generated_by }}
                  </span>
                </div>
                <div class="ad-draft-meta">
                  {{ h.taskName }}（{{ h.taskId }}） · 阶段 {{ h.stage + 1 }} ·
                  <code class="ad-item-id">{{ h.item.id }}</code>
                </div>
                <p class="ad-draft-stem">{{ stemOf(h.item) }}</p>
              </div>
              <div class="ad-item-tools">
                <button class="ad-btn-sm" @click="editDraft(h)">审阅 / 改写</button>
                <button class="ad-btn-sm" :disabled="saving" @click="approveDraft(h)">通过（发布）</button>
                <button class="ad-btn-sm ad-danger" :disabled="saving" @click="discardDraft(h)">删掉</button>
              </div>
            </div>
          </div>
          <div v-else class="ad-empty">
            <span class="ad-empty-icon">✅</span>
            <p>
              队列是空的。需要更多题时用命令行批量出题（默认写待审草稿）：<br />
              <code>python tools/generate_items.py --course {{ courseId }} --tasks 1.1,1.2,1.3 --type choice --count 3 --draft --apply</code>
            </p>
          </div>
        </section>
      </template>
    </main>

    <!-- ================= 新建课程弹窗 ================= -->
    <div v-if="showCreate" class="ad-mask" @click.self="showCreate = false">
      <div class="ad-modal">
        <div class="ad-modal-head">
          <h3 class="ad-h3">新建课程</h3>
          <button class="ad-btn-sm" @click="showCreate = false">✕</button>
        </div>
        <div class="ad-modal-body">
          <div class="ad-create-field">
            <label class="ad-label">课程名称</label>
            <input
              class="ad-input"
              v-model="createForm.name"
              placeholder="如 系统分析与设计"
              @keyup.enter="doCreate"
            />
            <p class="ad-hint">只填名称就行，课程内部的标识会自动生成。</p>
          </div>
          <div class="ad-create-field">
            <label class="ad-label">创建方式</label>
            <div class="ad-radio-group">
              <label class="ad-radio"><input type="radio" value="template" v-model="createForm.mode" /> 通用学科模板（推荐，含示例关卡与 5C 分类）</label>
              <label class="ad-radio"><input type="radio" value="blank" v-model="createForm.mode" /> 从零开始（空课程，后续在后台逐步添加）</label>
              <label class="ad-radio"><input type="radio" value="copy" v-model="createForm.mode" /> 复制现有课程</label>
            </div>
          </div>
          <div v-if="createForm.mode === 'copy'" class="ad-create-field">
            <label class="ad-label">源课程</label>
            <select class="ad-select" v-model="createForm.copyFrom">
              <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name || c.id }}</option>
            </select>
          </div>
          <p v-if="createError" class="ad-create-error">{{ createError }}</p>
        </div>
        <div class="ad-modal-foot">
          <button class="ad-btn-ghost" @click="showCreate = false">取消</button>
          <button class="ad-btn" :disabled="creating" @click="doCreate">{{ creating ? '创建中…' : '创建' }}</button>
        </div>
      </div>
    </div>

    <!-- ================= 智能体建议弹窗 ================= -->
    <div v-if="modal" class="ad-mask" @click.self="closeModal">
      <div class="ad-modal">
        <div class="ad-modal-head">
          <h3 class="ad-h3">{{ modal.title }}</h3>
          <button class="ad-btn-sm" @click="closeModal">✕</button>
        </div>
        <div class="ad-modal-body">
          <p v-if="modal.note" class="ad-hint">{{ modal.note }}</p>

          <!-- 能力维度建议 -->
          <template v-if="modal.kind === 'split'">
            <p class="ad-hint">
              智能体建议 {{ split.proposal?.dims?.length || 0 }} 个维度。写入后将「整体替换」现有维度与权重矩阵。
            </p>
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr><th style="width: 140px">id</th><th style="width: 160px">中文名</th><th>描述</th></tr>
                </thead>
                <tbody>
                  <tr v-for="d in split.proposal?.dims || []" :key="d.id">
                    <td><code>{{ d.id }}</code></td>
                    <td>{{ d.name }}</td>
                    <td class="ad-dim-name">{{ d.desc }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <h4 class="ad-h4">任务权重建议</h4>
            <div class="ad-table-wrap">
              <table class="ad-table">
                <thead>
                  <tr>
                    <th style="width: 160px">任务</th>
                    <th v-for="d in split.proposal?.dims || []" :key="d.id">{{ d.name || d.id }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, tid) in split.proposal?.task_ability || {}" :key="tid">
                    <td>{{ tid }}</td>
                    <td v-for="d in split.proposal?.dims || []" :key="d.id">
                      {{ Number(row[d.id] ?? 0).toFixed(2) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>

          <!-- 5C 建议 / 导入映射结果 -->
          <template v-else-if="research.proposal.length">
            <p v-if="research.notes" class="ad-hint">{{ research.notes }}</p>
            <p v-if="research.validation && !research.validation.ok" class="ad-warn">
              校验提示：{{ research.validation.dead_items?.length || 0 }} 条无门槛，
              {{ research.validation.unreachable?.length || 0 }} 条门槛不可达。
            </p>
            <div v-for="(o, i) in research.proposal" :key="i" class="ad-card ad-proposal">
              <div class="ad-card-head">
                <div>
                  <b>{{ o.title }}</b>
                  <span class="ad-chip">{{ catMeta(o.category).label }}</span>
                  <span class="ad-conf" :class="confClass(o.confidence || 'medium')">
                    {{ o.confidence || 'medium' }}
                  </span>
                </div>
              </div>
              <div class="ad-hint">{{ o.meta }} ｜ {{ o.desc }}</div>
              <div class="ad-prov-urls">
                <a
                  v-for="(u, ui) in o.source_urls || []"
                  :key="ui"
                  class="ad-link-out"
                  :href="u"
                  target="_blank"
                  rel="noopener noreferrer"
                >{{ u }}</a>
              </div>
              <div v-if="o.evidence" class="ad-prov-evidence">证据：{{ o.evidence }}</div>
              <div class="ad-dim-name">
                门槛：<span v-for="(v, k) in o.requirements || {}" :key="k">{{ k }}≥{{ v }}　</span>
              </div>
            </div>
            <div v-if="research.dropped.length" class="ad-warn">
              已丢弃 {{ research.dropped.length }} 条：
              <span v-for="(d, i) in research.dropped" :key="i">{{ d.title }}（{{ d.reason }}）　</span>
            </div>
            <p v-if="!research.proposal.length" class="ad-hint">没有可用的建议条目。</p>
          </template>

          <!-- 5C JSON 导入 -->
          <template v-else-if="modal.kind === 'import'">
            <p class="ad-hint">
              粘贴外部智能体产出的 JSON：<code>{ "items": [ { id, category, title, desc, meta, source_urls, evidence, confidence } ] }</code>
            </p>
            <textarea
              class="ad-input ad-textarea ad-code"
              rows="10"
              v-model="importText"
              placeholder='{"items":[{"category":"certificate","title":"...","source_urls":["https://..."],"confidence":"high"}]}'
            ></textarea>
            <div class="ad-actions ad-actions-left">
              <button class="ad-btn" :disabled="research.loading" @click="runImport">
                {{ research.loading ? '解析中…' : '预览映射结果' }}
              </button>
              <label class="ad-check">
                <input type="checkbox" v-model="requireSources" />
                <span>要求必须有来源链接</span>
              </label>
            </div>
          </template>

          <p v-else class="ad-hint">暂无建议内容。</p>
        </div>

        <div class="ad-modal-foot">
          <button class="ad-btn-ghost" @click="closeModal">取消</button>
          <button
            v-if="modal.kind === 'split'"
            class="ad-btn"
            :disabled="saving"
            @click="applySplit"
          >确认写入维度</button>
          <button
            v-else-if="modal.kind === 'outcome'"
            class="ad-btn"
            :disabled="saving"
            @click="applyResearch"
          >确认写入 5C（覆盖）</button>
          <button
            v-else-if="modal.kind === 'import' && research.proposal.length"
            class="ad-btn"
            :disabled="saving"
            @click="applyImport"
          >确认导入 {{ research.proposal.length }} 条</button>
        </div>
      </div>
    </div>

    <!-- ================= 智能体出题草稿（右侧抽屉，和编辑器并排看） ================= -->
    <div v-if="gen.open" class="ad-mask ad-mask-drawer" @click.self="gen.open = false">
      <div class="ad-modal ad-modal-wide ad-drawer">
        <div class="ad-modal-head">
          <div>
            <h3 class="ad-h3">智能体出题建议（{{ gen.items.length }} 道，已通过服务端校验）</h3>
            <p class="ad-hint ad-drawer-hint">
              左边是候选，右边是你正在编辑的题目 —— 勾选、就地改写，满意了再写进阶段。
            </p>
          </div>
          <button class="ad-btn-sm" @click="gen.open = false">✕</button>
        </div>
        <div class="ad-modal-body">
          <div class="ad-actions ad-actions-left">
            <button class="ad-btn-ghost" @click="pickAll(true)">全选</button>
            <button class="ad-btn-ghost" @click="pickAll(false)">全不选</button>
            <label class="ad-label">写入阶段</label>
            <select class="ad-select" v-model.number="gen.targetStage">
              <option v-for="s in stageTabs" :key="s.stage" :value="s.stage">
                阶段 {{ s.stage + 1 }}{{ s.title ? ' · ' + s.title : '' }}
              </option>
            </select>
            <span class="ad-hint">已勾选 {{ pickedCount }} / {{ gen.items.length }} 道（默认全选）</span>
          </div>

          <!-- 候选变多以后：先按题型收窄视野，再批量改分，最后决定"发布"还是"先存草稿" -->
          <div class="ad-actions ad-actions-left ad-gen-tools">
            <label class="ad-label">只看题型</label>
            <button
              class="ad-chip ad-chip-btn"
              :class="{ on: gen.filterType === '' }"
              @click="gen.filterType = ''"
            >全部 {{ gen.items.length }}</button>
            <button
              v-for="g in genTypes"
              :key="g.type"
              class="ad-chip ad-chip-btn"
              :class="{ on: gen.filterType === g.type }"
              @click="gen.filterType = g.type"
            >{{ typeLabel(g.type) }} {{ g.n }}</button>
            <button class="ad-btn-ghost" @click="pickFiltered(true)">选中本题型</button>
            <button class="ad-btn-ghost" @click="pickFiltered(false)">取消本题型</button>
            <label class="ad-label">批量分值</label>
            <input class="ad-input ad-input-sm ad-input-points" type="number" min="1" v-model.number="gen.bulkPoints" />
            <button class="ad-btn-ghost" @click="applyBulkPoints()">应用到已选（{{ pickedCount }}）</button>
          </div>

          <div v-for="row in genVisible" :key="row.i" class="ad-card ad-proposal">
            <div class="ad-card-head">
              <label class="ad-check">
                <input type="checkbox" v-model="gen.picked[row.i]" />
                <b>{{ row.it.title || `建议题目 ${row.i + 1}` }}</b>
              </label>
              <span class="ad-chip">{{ typeLabel(row.it.type) }}</span>
              <span class="ad-chip">{{ row.it.points ?? 100 }} 分</span>
            </div>
            <SchemaForm
              v-if="schemaOf(row.it.type)"
              :schema="schemaOf(row.it.type)"
              v-model="row.it.payload"
            />
            <p v-else class="ad-hint">该题型未提供 editor_schema。</p>
            <p class="ad-hint">勾选后可以「批量分值」统一改分，再决定发布还是存草稿。</p>
          </div>

          <div v-if="gen.rejected.length" class="ad-warn">
            服务端校验未通过 {{ gen.rejected.length }} 道：
            <span v-for="(r, i) in gen.rejected" :key="i">{{ r.title }}（{{ (r.problems || []).join('；') }}）　</span>
          </div>
          <div v-if="!gen.items.length" class="ad-empty">
            <span class="ad-empty-icon">🗂️</span>
            <p>还没有候选题目。先在上面填「知识点 / 题型 / 数量」，再点右上角
              <b>生成建议题目</b>；生成的每一道都会先过服务端校验，能在这里直接改。</p>
          </div>
        </div>
        <div class="ad-modal-foot ad-gen-foot">
          <div class="ad-gen-foot-hint">
            <b>发布</b> = 学生**马上**能在闯关页看到并计分；
            <b>存草稿</b> = 先进「草稿待审」队列，你在那里审完点「通过」才发布。
          </div>
          <div class="ad-gen-foot-btns">
            <button class="ad-btn-ghost" @click="gen.open = false">取消</button>
            <button class="ad-btn-ghost" :disabled="saving || !pickedCount" @click="commitGenerated(true)">
              存为草稿（{{ pickedCount }} 道）
            </button>
            <button class="ad-btn" :disabled="saving || !pickedCount" @click="commitGenerated(false)">
              {{ saving ? '写入中…' : `✅ 发布 ${pickedCount} 道（学生立刻可见）` }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 老师后台主页 —— **可视化出题，老师不写一行代码**。
 *
 * 核心复用件：
 *   - `SchemaForm`：题型插件在后端声明 editor_schema，前端自动渲染出题表单
 *   - `getRenderer`：直接复用学生端渲染器做「试答预览」
 *
 * 六个标签页：课程设置 / 关卡与任务 / 题目编辑 / 能力维度 / 5C 审核 / 学情总览
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Component } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import SchemaForm from '@/components/admin/SchemaForm.vue'
import {
  BookOpen, Library, Target, ListOrdered, FileText, ClipboardCheck, Trophy, Users,
} from 'lucide-vue-next'
import BadgePicker from '@/components/BadgePicker.vue'
import { getRenderer } from '@/question-types'
import { getCourses, getQuestionTypes, createCourse, duplicateCourse, type CourseMeta, type QuestionItem, type StageDef } from '@/api/course'
import type { QuestionTypeMeta } from '@/question-types/types'
import {
  addItem,
  approveDrafts,
  agentAbilitySplit,
  agentGenerateItems,
  agentOutcomeImport,
  agentOutcomeResearch,
  deleteItem,
  restoreItem as restoreAdminItem,
  getAdminPack,
  getGradebook,
  previewAdminItem,
  saveAbilityDims,
  saveCategories,
  saveCourse,
  saveLevels,
  saveOutcomes,
  getHardItems,
  getMyClasses,
  saveStages,
  saveNodeResources,
  uploadResourceFile,
  type NodeResource,
  saveTaskAbility,
  type AbilityDim,
  type AbilitySplitProposal,
  type AdminPack,
  type AdminVerdict,
  type CategoryMeta,
  type Confidence,
  type GeneratedItem,
  type Gradebook,
  type HardItem,
  type OutcomeItem,
  type OutcomeProposal,
  type OutcomeValidation,
  type PackLevel,
  type PackStats,
  type PackTask,
   type TaskAbilityMap,
   type TeacherClass,
   addKnowledgeNode,
   deleteKnowledgeNode,
   uploadTextbook,
 } from '@/api/admin'
import { useSubjectPack } from '@/composables/useSubjectPack'

// --------------------------------------------------------------------------
// 常量
// --------------------------------------------------------------------------

type TabId = 'course' | 'levels' | 'items' | 'ability' | 'outcomes' | 'gradebook' | 'textbook' | 'review'
type DraftKey = TabId

/**
 * 侧栏按**老师实际备课顺序**排列，不是按代码模块排列：
 *   建课 → 攒知识 → 定能力 → 切关卡 → 出题 → 审草稿 → 审 5C → 看学情
 * seq 只是界面上的步骤号，改顺序时一起改。
 */
const TABS: { id: TabId; icon: Component; label: string; seq: number; hint: string }[] = [
  { id: 'course', icon: BookOpen, label: '课程设置', seq: 1, hint: '课程名、专业方向、主题色' },
  { id: 'textbook', icon: Library, label: '知识库导入', seq: 2, hint: '教材/资料 → 知识点 → 挂 PPT 视频' },
  { id: 'ability', icon: Target, label: '能力维度', seq: 3, hint: '这门课要培养哪些能力' },
  { id: 'levels', icon: ListOrdered, label: '关卡与任务', seq: 4, hint: '把知识点切成关卡和任务' },
  { id: 'items', icon: FileText, label: '题目编辑', seq: 5, hint: '给每个任务出题' },
  { id: 'review', icon: ClipboardCheck, label: '草稿待审', seq: 6, hint: '审核智能体生成的题目' },
  { id: 'outcomes', icon: Trophy, label: '5C 审核', seq: 7, hint: '审核赛证研岗目标条目' },
  { id: 'gradebook', icon: Users, label: '学情总览', seq: 8, hint: '学生进度与成绩' },
]

const THEME_KEYS = ['primary', 'secondary', 'accent', 'background'] as const
const THEME_LABELS: Record<string, string> = {
  primary: '主色',
  secondary: '辅色',
  accent: '强调色',
  background: '背景色',
}

/** 题型分组：key -> 中文名（与后端 TypeCategory 一一对应） */
const CATEGORY_ORDER = ['objective', 'interactive', 'structure', 'lab', 'subjective']
const CATEGORY_LABELS: Record<string, string> = {
  objective: '客观题',
  interactive: '交互题',
  structure: '结构题',
  lab: '实验题',
  subjective: '主观题',
}

const DEFAULT_CATEGORIES: Record<string, CategoryMeta> = {
  course: { label: '课', icon: '📚', color: '#111827', desc: '进阶课程与学分', researchable: true },
  competition: { label: '赛', icon: '🏆', color: '#6B7280', desc: '学科竞赛与获奖', researchable: true },
  certificate: { label: '证', icon: '🎖️', color: '#374151', desc: '职业资格认证', researchable: true },
  research: { label: '研', icon: '🔬', color: '#6B7280', desc: '科研项目与论文', researchable: true },
  position: { label: '岗', icon: '💼', color: '#F87171', desc: '岗位匹配与实习', researchable: true },
}

// --------------------------------------------------------------------------
// 基础状态
// --------------------------------------------------------------------------

const { currentCourseId, setCurrentCourse, invalidate: invalidateManifest } = useSubjectPack()
const courseId = currentCourseId

const tab = ref<TabId>('course')
const courses = ref<any[]>([])
const pack = ref<AdminPack | null>(null)
const loading = ref(false)
//: 记住的课程已不存在（被删/改名）—— 重试无用，要引导去选课中心
const courseMissing = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)
/** 401/403 多半是"没登录/不是老师"，给一句人话而不是甩一个状态码 */
const needsTeacherLogin = computed(
  () =>
    !!error.value &&
    /401|403|Unauthorized|Forbidden|未授权|权限|需要登录|未登录|请先登录|teacher/i.test(error.value)
)

const toast = ref<{ text: string; type: 'ok' | 'err' } | null>(null)
let toastTimer: ReturnType<typeof setTimeout> | null = null

function notify(text: string, type: 'ok' | 'err' = 'ok') {
  toast.value = { text, type }
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = null
  }, 2600)
}

function errText(e: any): string {
  return e?.response?.data?.detail || e?.response?.data?.message || e?.message || '操作失败'
}

function clone<T>(v: T): T {
  if (v === undefined) return v
  return JSON.parse(JSON.stringify(v)) as T
}

// --------------------------------------------------------------------------
// 草稿（各标签页独立，保存后只重载对应草稿）
// --------------------------------------------------------------------------

const courseForm = ref<CourseMeta>({ id: '', name: '' })
const levelsDraft = ref<PackLevel[]>([])
const dimsDraft = ref<AbilityDim[]>([])
const matrixDraft = ref<TaskAbilityMap>({})
const outcomesDraft = ref<OutcomeItem[]>([])
const categoriesDraft = ref<Record<string, CategoryMeta>>({})
const stagesDraft = ref<StageDef[]>([])
const selectedTaskId = ref('')
const activeStage = ref(0)
const activeCat = ref('course')

// --------------------------------------------------------------------------
// 题型
// --------------------------------------------------------------------------

const qtypes = ref<QuestionTypeMeta[]>([])

async function loadQuestionTypes() {
  try {
    const res = await getQuestionTypes()
    qtypes.value = res.types ?? []
  } catch {
    qtypes.value = []
  }
}

const groupedTypes = computed(() => {
  const groups: { key: string; label: string; types: QuestionTypeMeta[] }[] = []
  for (const k of CATEGORY_ORDER) {
    const types = qtypes.value.filter((t) => (t.category || 'objective') === k)
    if (types.length) groups.push({ key: k, label: CATEGORY_LABELS[k] ?? k, types })
  }
  for (const t of qtypes.value) {
    const k = t.category || 'objective'
    if (!CATEGORY_ORDER.includes(k)) {
      const g = groups.find((x) => x.key === k)
      if (g) g.types.push(t)
      else groups.push({ key: k, label: CATEGORY_LABELS[k] ?? k, types: [t] })
    }
  }
  return groups
})

function typeMeta(id: string): QuestionTypeMeta | null {
  return qtypes.value.find((t) => t.id === id) ?? null
}

function typeLabel(id: string): string {
  const m = typeMeta(id)
  return m ? `${m.icon} ${m.label}` : id
}

function schemaOf(id: string): Record<string, any> | null {
  return typeMeta(id)?.editor_schema ?? null
}

// --------------------------------------------------------------------------
// 派生数据
// --------------------------------------------------------------------------

const packTasks = computed<PackTask[]>(() =>
  (pack.value?.levels ?? []).flatMap((lv) => lv.tasks ?? [])
)

const catKeys = computed<string[]>(() => {
  const keys = Object.keys(pack.value?.categories ?? {})
  return keys.length ? keys : Object.keys(DEFAULT_CATEGORIES)
})

function catMeta(key: string): CategoryMeta {
  const meta = pack.value?.categories?.[key]
  if (meta) return meta
  return DEFAULT_CATEGORIES[key] ?? { label: key, icon: '•' }
}

const statCards = computed(() => {
  const s: PackStats | undefined = pack.value?.stats
  return [
    { label: '关卡数', value: s?.levels ?? 0 },
    { label: '任务数', value: s?.tasks ?? 0 },
    { label: '阶段数', value: s?.stages ?? 0 },
    { label: '题目数', value: s?.items ?? 0 },
    { label: '能力维度', value: s?.ability_dims ?? 0 },
    { label: '5C 条数', value: s?.outcomes ?? 0 },
    { label: '知识点', value: s?.knowledge_nodes ?? 0 },
    { label: '满分', value: s?.max_score ?? 0 },
  ]
})

const tagText = computed(() => (courseForm.value.tags || []).join(', '))

// --------------------------------------------------------------------------
// 加载 / 同步
// --------------------------------------------------------------------------

function normalizeCourse(c: CourseMeta | undefined): CourseMeta {
  const base: CourseMeta = { id: '', name: '' }
  const merged: CourseMeta = { ...base, ...(c ?? {}) }
  merged.theme = {
    primary: '#111827',
    secondary: '#111827',
    accent: '#6B7280',
    background: '#FFFFFF',
    ...(c?.theme ?? {}),
  }
  merged.tags = Array.isArray(c?.tags) ? [...(c!.tags as string[])] : []
  return merged
}

function ensureSelectedTask() {
  const ids = packTasks.value.map((t) => t.id)
  if (!selectedTaskId.value || !ids.includes(selectedTaskId.value)) {
    selectedTaskId.value = ids[0] ?? ''
  }
}

function syncCourse() {
  if (!pack.value) return
  courseForm.value = normalizeCourse(pack.value.course)
}

function syncLevels() {
  levelsDraft.value = clone(pack.value?.levels ?? [])
}

function syncAbility() {
  dimsDraft.value = clone(pack.value?.ability_dims ?? [])
  const m: TaskAbilityMap = {}
  for (const t of packTasks.value) m[t.id] = { ...(pack.value?.task_ability?.[t.id] ?? {}) }
  matrixDraft.value = m
}

function syncOutcomes() {
  outcomesDraft.value = clone(pack.value?.outcomes ?? [])
  const raw = pack.value?.categories ?? {}
  const next: Record<string, CategoryMeta> = {}
  for (const k of catKeys.value) {
    next[k] = { ...(DEFAULT_CATEGORIES[k] ?? { label: k }), ...(raw[k] ?? {}) }
  }
  categoriesDraft.value = next
  if (!catKeys.value.includes(activeCat.value)) activeCat.value = catKeys.value[0] ?? 'course'
}

function syncStages() {
  stagesDraft.value = clone(pack.value?.stages?.[selectedTaskId.value] ?? [])
  const tabs = stageTabs.value
  if (!tabs.some((s) => s.stage === activeStage.value)) {
    activeStage.value = tabs.length ? tabs[0].stage : 0
  }
}

function syncAll() {
  ensureSelectedTask()
  syncCourse()
  syncLevels()
  syncAbility()
  syncOutcomes()
  syncStages()
}

/** 只重载某个草稿，避免把别的标签页未保存的改动冲掉 */
async function refresh(which?: DraftKey) {
  try {
    pack.value = await getAdminPack(courseId.value)
    ensureSelectedTask()
    if (!which || which === 'course') syncCourse()
    if (!which || which === 'levels') syncLevels()
    if (!which || which === 'ability') syncAbility()
    if (!which || which === 'outcomes') syncOutcomes()
    if (!which || which === 'items') syncStages()
  } catch (e) {
    notify(errText(e), 'err')
  }
}

async function reloadPack() {
  loading.value = true
  error.value = null
  courseMissing.value = false
  try {
    pack.value = await getAdminPack(courseId.value)
    syncAll()
    // 后台内容变了，学生端的 manifest 缓存必须作废（同页路由跳转不会重新请求）
    invalidateManifest()
  } catch (e: any) {
    const msg = errText(e)
    const status = e?.response?.status
    error.value = msg
    pack.value = null
    // 课程被删除/改名后，localStorage 里的 id 会一直指向它，每次进来都撞同一个 404。
    // 这里识别出来就清掉记录，并引导去选课中心。
    if (status === 404 || /课程不存在|尚未登记归属|学科包不存在/.test(String(msg))) {
      courseMissing.value = true
      try {
        localStorage.removeItem('dsh_course_id')
      } catch {
        /* 隐私模式 */
      }
    }
  } finally {
    loading.value = false
  }
}

async function loadCourses() {
  try {
    const res = await getCourses()
    courses.value = res.courses ?? []
  } catch {
    courses.value = []
  }
}

// --------------------------------------------------------------------------
// 新建课程
// --------------------------------------------------------------------------
const showCreate = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = ref<{ id: string; name: string; mode: 'template' | 'blank' | 'copy'; copyFrom: string }>({
  id: '', name: '', mode: 'blank', copyFrom: '',
})

function openCreateDialog() {
  createForm.value = { id: '', name: '', mode: 'blank', copyFrom: courses.value[0]?.id ?? '' }
  createError.value = ''
  showCreate.value = true
}

function buildBlankPack(id: string, name: string) {
  return {
    pack_version: 1,
    course: { id, name, direction: '', description: '', institution: '', term: '', theme: { primary: '#111827', secondary: '#374151', accent: '#6B7280', background: '#FFFFFF' }, tags: [] },
    levels: [],
    ability_dims: [],
    task_ability: {},
    outcomes: [],
    categories: DEFAULT_CATEGORIES,
    knowledge: { nodes: [], edges: [], task_node_map: {} },
    stages: {},
    env_templates: [],
    agents: {},
  }
}

function buildTemplatePack(id: string, name: string) {
  const p = buildBlankPack(id, name)
  p.levels = [
    {
      lv: 1, title: '第一关 · 入门', stars: 1,
      bg: 'linear-gradient(135deg,#374151 0%,#6EE7B7 100%)',
      goal: '掌握基础概念，完成入门操作', badge: null,
      tasks: [
        { id: '1.1', name: '任务一', description: '请在此填写任务的业务场景与要求', reward: { base: 100, bonus: 0 }, estimate_minutes: 15, knowledge_nodes: [] },
        { id: '1.2', name: '任务二', description: '请在此填写任务的业务场景与要求', reward: { base: 100, bonus: 0 }, estimate_minutes: 15, knowledge_nodes: [] },
      ],
    },
    {
      lv: 2, title: '第二关 · 进阶', stars: 2,
      bg: 'linear-gradient(135deg,#374151 0%,#5EEAD4 100%)',
      goal: '综合运用所学知识解决实际问题', badge: null,
      tasks: [
        { id: '2.1', name: '任务三', description: '请在此填写任务的业务场景与要求', reward: { base: 120, bonus: 20 }, estimate_minutes: 20, knowledge_nodes: [] },
      ],
    },
  ]
  return p
}

async function doCreate() {
  const { id, name, mode, copyFrom } = createForm.value
  const tname = name.trim()
  if (!tname) { createError.value = '请填写课程名称'; return }
  // 标识自动生成：老师只需要起名字，不该被 URL 规则绊住
  let tid = id.trim()
  if (!tid) {
    tid = 'c-' + Date.now().toString(36).slice(-6)
    while (courses.value.some((c) => c.id === tid)) {
      tid = 'c-' + Math.random().toString(36).slice(2, 8)
    }
  }
  if (!/^[a-zA-Z0-9_-]+$/.test(tid)) { createError.value = '课程标识只允许字母、数字、-、_'; return }
  if (courses.value.some((c) => c.id === tid)) { createError.value = `课程标识已存在：${tid}`; return }
  creating.value = true
  createError.value = ''
  try {
    if (mode === 'copy') {
      if (!copyFrom) { createError.value = '请选择源课程'; return }
      await duplicateCourse(copyFrom, tid, tname)
    } else {
      const p = mode === 'template' ? buildTemplatePack(tid, tname) : buildBlankPack(tid, tname)
      await createCourse(p)
    }
    showCreate.value = false
    notify('课程已创建，已切换到新课程')
    await loadCourses()
    setCurrentCourse(tid)
    await reloadPack()
  } catch (e: any) {
    createError.value = errText(e)
  } finally {
    creating.value = false
  }
}

// --------------------------------------------------------------------------
// ---- 知识图谱：知识点资源编辑 ----
const resNodeId = ref('')
const resDraft = ref<NodeResource[]>([])
const resNewType = ref('video')
const resNewTitle = ref('')
const resNewUrl = ref('')
const resSaving = ref(false)

const knowledgeNodes = computed<any[]>(() => pack.value?.knowledge?.nodes ?? [])

function onResNodeChange(e: Event) {
  resNodeId.value = (e.target as HTMLSelectElement).value
  const n = knowledgeNodes.value.find((x: any) => x.id === resNodeId.value)
  resDraft.value = clone(n?.resources ?? [])
}

function addNodeResource() {
  const title = resNewTitle.value.trim()
  const url = resNewUrl.value.trim()
  if (!title && !url) return
  resDraft.value.push({ type: resNewType.value, title, url, description: '' })
  resNewTitle.value = ''
  resNewUrl.value = ''
}

async function saveNodeResourcesNow() {
  if (!resNodeId.value) return
  resSaving.value = true
  try {
    await saveNodeResources(courseId.value, resNodeId.value, resDraft.value)
    const n = knowledgeNodes.value.find((x: any) => x.id === resNodeId.value)
    if (n) n.resources = clone(resDraft.value)
    // 学生端读的是自己的 manifest 缓存，不失效就看不到刚加的 PPT/视频/文档
    invalidateManifest()
    notify('知识点资源已保存')
  } catch (e: any) {
    notify(errText(e))
  } finally {
    resSaving.value = false
  }
}

const resFileInput = ref<HTMLInputElement | null>(null)
const resUploading = ref(false)

async function onResFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  if (!f) return
  resUploading.value = true
  try {
    const r = await uploadResourceFile(courseId.value, f)
    resDraft.value.push({ type: r.type, title: r.title || f.name, url: r.url, description: '' })
    notify(`已上传：${r.title || f.name}`)
  } catch (e: any) {
    notify(errText(e))
  } finally {
    resUploading.value = false
    input.value = ''
  }
}

// 知识库导入（教材解析 → 知识点 → 资源挂载）
// --------------------------------------------------------------------------
const textbookFileInput = ref<HTMLInputElement | null>(null)
const textbookFile = ref<File | null>(null)
const textbookUploading = ref(false)
const textbookReplace = ref(true)
const textbookError = ref('')
const textbookResult = ref<any>(null)
//: 知识点划分方式：auto=规则优先 / ai=LLM 语义划分 / rule=纯规则
const textbookDivideMode = ref<'auto' | 'rule' | 'ai'>('auto')

function onTextbookFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  textbookFile.value = input.files?.[0] ?? null
  textbookError.value = ''
  textbookResult.value = null
}

async function doUploadTextbook() {
  if (!textbookFile.value) return
  textbookUploading.value = true
  textbookError.value = ''
  textbookResult.value = null
  try {
    const res = await uploadTextbook(courseId.value, textbookFile.value, textbookReplace.value, textbookDivideMode.value)
    textbookResult.value = res
    notify(
      `教材解析完成：${res.sections_count} 个章节，新建 ${res.nodes_created} 个知识点，` +
        `复用 ${res.nodes_reused} 个，挂载 ${res.resources_added} 条教材资源`,
    )
    await reloadPack()
    // 学生端是同页路由跳转、不会重新请求 manifest；不失效就会一直看到导入前的旧知识点
    invalidateManifest()
  } catch (e: any) {
    textbookError.value = errText(e)
  } finally {
    textbookUploading.value = false
  }
}

// --------------------------------------------------------------------------
// 手动添加 / 删除知识点
// --------------------------------------------------------------------------

const newNodeName = ref('')
const newNodeParent = ref('')
const newNodeChapter = ref<number | null>(null)
const newNodeDesc = ref('')
const nodeAdding = ref(false)
const nodeDeleting = ref('')
const nodeError = ref('')

/** 平铺节点 → 树序（父在前、子紧随其后带 __depth），表格/下拉共用。
 *  ID 本身是数字层级（1 / 1.1），但排序仍按 parent 关系组织，孤儿节点按顶层兜底展示。 */
const knowledgeTree = computed<any[]>(() => {
  const nodes: any[] = pack.value?.knowledge?.nodes ?? []
  const kidsByParent: Record<string, any[]> = {}
  for (const n of nodes) {
    if (n.parent) (kidsByParent[n.parent] ??= []).push(n)
  }
  const out: any[] = []
  const walk = (n: any, depth: number) => {
    out.push({ ...n, __depth: depth, __children: (kidsByParent[n.id] || []).length })
    for (const k of kidsByParent[n.id] || []) walk(k, depth + 1)
  }
  for (const n of nodes) {
    if (!n.parent || !(nodes.some((x: any) => x.id === n.parent))) walk(n, 0)
  }
  return out
})

async function doAddNode() {
  const name = newNodeName.value.trim()
  if (!name) return
  nodeAdding.value = true
  nodeError.value = ''
  try {
    await addKnowledgeNode(courseId.value, {
      name,
      parent: newNodeParent.value || null,
      chapter: newNodeChapter.value ?? null,
      description: newNodeDesc.value.trim(),
    })
    notify(`知识点「${name}」已添加`)
    newNodeName.value = ''
    newNodeParent.value = ''
    newNodeChapter.value = null
    newNodeDesc.value = ''
    await reloadPack()
  } catch (e: any) {
    nodeError.value = errText(e)
  } finally {
    nodeAdding.value = false
  }
}

async function doDeleteNode(n: any) {
  const kids = knowledgeNodes.value.filter((x: any) => x.parent === n.id)
  const msg = kids.length
    ? `确定删除知识点「${n.name}」吗？它下面的 ${kids.length} 个子知识点、它上面的 ${(n.resources || []).length} 条资源、以及任务/图谱里的关联会一并清理。`
    : `确定删除知识点「${n.name}」吗？它上面的 ${(n.resources || []).length} 条资源、以及任务/图谱里的关联会一并清理。`
  if (!window.confirm(msg)) return
  nodeDeleting.value = n.id
  nodeError.value = ''
  try {
    await deleteKnowledgeNode(courseId.value, n.id)
    const cascade = kids.length ? `（含 ${kids.length} 个子知识点）` : ''
    notify(`知识点「${n.name}」已删除${cascade}`)
    if (resNodeId.value === n.id) resNodeId.value = ''
    await reloadPack()
  } catch (e: any) {
    nodeError.value = errText(e)
  } finally {
    nodeDeleting.value = ''
  }
}

function switchTab(id: TabId) {
  tab.value = id
  if (id === 'gradebook' && !gradebook.value.data) void loadGradebook()
}

/** 学情/难点是**按课程**取的，换课前必须清掉，否则会显示上一门课的学生和难点题 */
function clearCourseScopedCache() {
  gradebook.value = { loading: false, data: null }
  hard.value = { loading: false, available: false, items: [] }
  activeCat.value = 'course'
}

/** 每个页签是否有未保存改动 —— 导航上打红点，避免"改了两处只保存一处" */
const tabDirty = computed<Record<string, boolean>>(() => {
  const p = pack.value
  if (!p) return {}
  const eq = (a: any, b: any) => JSON.stringify(a) === JSON.stringify(b)
  const cats: Record<string, any> = {}
  for (const k of Object.keys(p.categories ?? {})) cats[k] = (p.categories as any)[k]
  return {
    course: !eq(courseForm.value, normalizeCourse(p.course)),
    levels: !eq(levelsDraft.value, p.levels ?? []),
    items: !eq(stagesDraft.value, (p.stages ?? {})[selectedTaskId.value] ?? []),
    ability:
      !eq(dimsDraft.value, p.ability_dims ?? []) ||
      !eq(matrixDraft.value, p.task_ability ?? {}),
    outcomes: !eq(outcomesDraft.value, p.outcomes ?? []) || !eq(categoriesDraft.value, cats),
  }
})

const dirtyCount = computed(() => Object.values(tabDirty.value).filter(Boolean).length)

const savingAll = ref(false)

/**
 * 一键保存：按依赖顺序把有改动的草稿依次提交。
 * 顺序有讲究 —— 关卡要先于阶段（阶段挂在任务下），维度要先于权重矩阵。
 * 各 doSave* 内部是 try/catch + notify，不会抛错；
 * 所以用"保存后 tabDirty 是否还亮着"来判断这一步到底成没成。
 */
async function saveAll() {
  if (savingAll.value) return
  savingAll.value = true
  const steps: { key: string; label: string; run: () => Promise<void> }[] = [
    { key: 'course', label: '课程信息', run: doSaveCourse },
    { key: 'levels', label: '关卡与任务', run: doSaveLevels },
    { key: 'items', label: '阶段与题目', run: doSaveStages },
    {
      key: 'ability',
      label: '能力维度',
      run: async () => {
        await doSaveDims()
        await doSaveMatrix()
      },
    },
    {
      key: 'outcomes',
      label: '5C 目标库',
      run: async () => {
        await doSaveOutcomes()
        await doSaveCategories()
      },
    },
  ]
  const done: string[] = []
  const failed: string[] = []
  try {
    for (const st of steps) {
      if (!tabDirty.value[st.key]) continue
      await st.run()
      await nextTick()
      if (tabDirty.value[st.key]) failed.push(st.label)
      else done.push(st.label)
    }
    if (!done.length && !failed.length) notify('没有需要保存的改动')
    else if (failed.length)
      notify(`已保存 ${done.length} 项；${failed.join('、')} 没存成，看上面的错误提示`, 'err')
    else notify(`已全部保存：${done.join('、')}`)
  } finally {
    savingAll.value = false
  }
}

/** 各面板是否有未保存的改动（切课程前提示，避免静默丢弃） */
function hasUnsavedDrafts(): boolean {
  const p = pack.value
  if (!p) return false
  const eq = (a: any, b: any) => JSON.stringify(a) === JSON.stringify(b)
  return (
    !eq(courseForm.value, normalizeCourse(p.course)) ||
    !eq(levelsDraft.value, p.levels ?? []) ||
    !eq(dimsDraft.value, p.ability_dims ?? []) ||
    !eq(outcomesDraft.value, p.outcomes ?? []) ||
    !eq(stagesDraft.value, (p.stages ?? {})[selectedTaskId.value] ?? [])
  )
}

async function onCourseChange(e: Event) {
  const el = e.target as HTMLSelectElement
  const id = el.value
  if (id === courseId.value) return
  if (hasUnsavedDrafts() && !window.confirm('当前学科包还有未保存的改动，切换后会丢失。确定切换吗？')) {
    el.value = courseId.value // 把下拉框拨回原课程
    return
  }
  setCurrentCourse(id)
  clearCourseScopedCache()
  await reloadPack()
  // 正停在「学情总览」时换课，要立刻按新课程重取，别让面板空着
  if (tab.value === 'gradebook') void loadGradebook()
}

watch(selectedTaskId, () => {
  activeStage.value = 0
  syncStages()
})

/**
 * 未保存提醒：关标签页 / 离开后台时拦一下。
 * 原来只有「切换学科包」会提示 —— 而最常见的丢改动方式是点「选课中心 →」或直接关窗口。
 */
function onBeforeUnload(e: BeforeUnloadEvent) {
  if (!hasUnsavedDrafts()) return
  e.preventDefault()
  e.returnValue = ''
}
onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', onBeforeUnload))

onBeforeRouteLeave(() => {
  if (!hasUnsavedDrafts()) return true
  return window.confirm('还有未保存的改动，离开后会丢失。确定离开？')
})

onMounted(async () => {
  await Promise.all([loadCourses(), loadQuestionTypes()])
  // 班级列表：从本地存的 user_id 取（老师登录后才有）
  const uid = Number(localStorage.getItem('user_id') || 0)
  if (uid) myClasses.value = await getMyClasses(uid)
  await reloadPack()
})

// --------------------------------------------------------------------------
// ① 课程设置
// --------------------------------------------------------------------------

function themeValue(k: string): string {
  return (courseForm.value.theme as any)?.[k] ?? '#000000'
}

function setTheme(k: string, e: Event) {
  const v = (e.target as HTMLInputElement).value
  if (!courseForm.value.theme) courseForm.value.theme = {}
  ;(courseForm.value.theme as any)[k] = v
}

function setTags(e: Event) {
  const raw = (e.target as HTMLInputElement).value
  courseForm.value.tags = raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
}

async function doSaveCourse() {
  if (!courseForm.value.name?.trim()) {
    notify('课程名称不能为空', 'err')
    return
  }
  saving.value = true
  try {
    await saveCourse(courseId.value, clone(courseForm.value))
    await refresh('course')
    notify('课程信息已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

// --------------------------------------------------------------------------
// ④ 关卡与任务
// --------------------------------------------------------------------------

function addLevel() {
  const lv = levelsDraft.value.length ? Math.max(...levelsDraft.value.map((l) => l.lv)) + 1 : 1
  levelsDraft.value.push({
    lv,
    title: `关卡 ${lv}`,
    stars: Math.min(5, lv),
    bg: 'linear-gradient(135deg,#111827 0%,#111827 100%)',
    goal: '',
    badge: null,
    tasks: [],
  })
}

function removeLevel(i: number) {
  const lv = levelsDraft.value[i]
  if (!lv) return
  if (!window.confirm(`确定删除关卡「${lv.title}」？其下任务也会一并删除。`)) return
  levelsDraft.value.splice(i, 1)
}

function moveLevel(i: number, d: number) {
  const j = i + d
  if (j < 0 || j >= levelsDraft.value.length) return
  const arr = levelsDraft.value
  ;[arr[i], arr[j]] = [arr[j], arr[i]]
}


function addTask(lv: PackLevel) {
  if (!Array.isArray(lv.tasks)) lv.tasks = []
  const n = lv.tasks.length + 1
  lv.tasks.push({
    id: `${lv.lv}.${n}`,
    name: `新任务 ${n}`,
    description: '',
    reward: { base: 100, bonus: 0 },
    estimate_minutes: 15,
    knowledge_nodes: [],
  })
}

function removeTask(lv: PackLevel, i: number) {
  const t = lv.tasks?.[i]
  if (!t) return
  if (!window.confirm(`确定删除任务「${t.name || t.id}」？其下的题目也会一并删除。`)) return
  lv.tasks.splice(i, 1)
}

function moveTask(lv: PackLevel, i: number, d: number) {
  const j = i + d
  if (j < 0 || j >= lv.tasks.length) return
  const arr = lv.tasks
  ;[arr[i], arr[j]] = [arr[j], arr[i]]
}

// ---------------- 拖拽排序（任务 / 题目） ----------------
// 上下箭头按钮保留（键盘/小屏更稳），拖拽是多给一条"长列表里一次挪到位"的路。
// 顺序直接改 draft 数组，保存时按数组顺序落盘（任务 id 不变，只变先后）。
const dragTask = ref<{ lv: PackLevel; i: number } | null>(null)
const dragItem = ref<number>(-1)

function dragTaskStart(lv: PackLevel, i: number) {
  dragTask.value = { lv, i }
}
function dragTaskDrop(lv: PackLevel, i: number) {
  const d = dragTask.value
  dragTask.value = null
  if (!d || d.lv !== lv || d.i === i) return
  const arr = lv.tasks
  const [moved] = arr.splice(d.i, 1)
  arr.splice(i, 0, moved)
}
function dragItemStart(i: number) {
  dragItem.value = i
}
function dragItemDrop(i: number) {
  const from = dragItem.value
  dragItem.value = -1
  const list = currentStage.value?.items
  if (from < 0 || from === i || !list) return
  const [moved] = list.splice(from, 1)
  list.splice(i, 0, moved)
}

function validateLevels(): string | null {
  if (!levelsDraft.value.length) return '至少需要一个关卡'
  const seen = new Set<string>()
  for (const lv of levelsDraft.value) {
    if (!lv.title?.trim()) return `关卡 L${lv.lv} 缺少段位名`
    for (const t of lv.tasks ?? []) {
      const id = (t.id || '').trim()
      if (!id) return `关卡 L${lv.lv} 中有任务缺少 id`
      if (seen.has(id)) return `任务 id 重复：${id}`
      seen.add(id)
      if (!t.reward) t.reward = { base: 100, bonus: 0 }
    }
  }
  return null
}

async function doSaveLevels() {
  const problem = validateLevels()
  if (problem) {
    notify(problem, 'err')
    return
  }
  saving.value = true
  try {
    await saveLevels(courseId.value, clone(levelsDraft.value))
    await refresh('levels')
    notify('关卡与任务已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

function resetLevels() {
  syncLevels()
  notify('已放弃关卡改动')
}

// --------------------------------------------------------------------------
// ⑤ 题目编辑
// --------------------------------------------------------------------------

const typePickerOpen = ref(false)

const stageTabs = computed<StageDef[]>(() =>
  [...stagesDraft.value].sort((a, b) => a.stage - b.stage)
)

const currentStage = computed<StageDef | null>(
  () => stageTabs.value.find((s) => s.stage === activeStage.value) ?? null
)

const currentItems = computed<QuestionItem[]>(() => currentStage.value?.items ?? [])

interface EditorState {
  mode: 'new' | 'edit'
  stage: number
  itemId: string
  typeId: string
  title: string
  points: number
  payload: Record<string, any>
}

const editing = ref<EditorState | null>(null)
const previewAnswer = ref<any>(undefined)
const previewVerdict = ref<AdminVerdict | null>(null)
const previewing = ref(false)

const editingSchema = computed<Record<string, any> | null>(() =>
  editing.value ? schemaOf(editing.value.typeId) : null
)

const previewRenderer = computed(() =>
  editing.value ? getRenderer(editing.value.typeId) : undefined
)

const previewItem = computed<QuestionItem | null>(() => {
  const e = editing.value
  if (!e) return null
  return { id: e.itemId, type: e.typeId, title: e.title, points: e.points, payload: e.payload }
})

/** 依据 editor_schema 生成 payload 初值 */
function defaultForSchema(sub: Record<string, any> | undefined): any {
  if (!sub) return ''
  if (sub.default !== undefined) return sub.default
  const t = Array.isArray(sub.type) ? sub.type.find((x: string) => x !== 'null') : sub.type
  if (t === 'object') return initialPayload(sub)
  if (t === 'array') return []
  if (t === 'integer' || t === 'number') return typeof sub.minimum === 'number' ? sub.minimum : 0
  if (t === 'boolean') return false
  if (Array.isArray(sub.enum) && sub.enum.length) return sub.enum[0]
  return ''
}

function initialPayload(schema: Record<string, any> | null | undefined): Record<string, any> {
  const props = schema?.properties
  if (!props) return {}
  const out: Record<string, any> = {}
  for (const [k, sub] of Object.entries<Record<string, any>>(props)) out[k] = defaultForSchema(sub)
  return out
}

function nextItemId(taskId: string, stage: number): string {
  const used = new Set<string>()
  for (const st of stagesDraft.value) for (const it of st.items ?? []) used.add(it.id)
  let n = (stagesDraft.value.find((s) => s.stage === stage)?.items?.length ?? 0) + 1
  let id = `${taskId}-${stage}-${n}`
  while (used.has(id)) {
    n += 1
    id = `${taskId}-${stage}-${n}`
  }
  return id
}

function openTypePicker() {
  if (!selectedTaskId.value) {
    notify('请先选择任务', 'err')
    return
  }
  typePickerOpen.value = !typePickerOpen.value
}

function startNewItem(ty: QuestionTypeMeta) {
  lastAutoJson = ''
  typePickerOpen.value = false
  lastAutoJson = ''
  previewAnswer.value = undefined
  previewVerdict.value = null
  editing.value = {
    mode: 'new',
    stage: activeStage.value,
    itemId: nextItemId(selectedTaskId.value, activeStage.value),
    typeId: ty.id,
    title: ty.label,
    points: 100,
    payload: initialPayload(ty.editor_schema),
  }
}

function editExisting(it: QuestionItem) {
  lastAutoJson = ''
  const st = stageTabs.value.find((s) => (s.items ?? []).some((x) => x.id === it.id))
  lastAutoJson = ''
  previewAnswer.value = undefined
  previewVerdict.value = null
  editing.value = {
    mode: 'edit',
    stage: st ? st.stage : activeStage.value,
    itemId: it.id,
    typeId: it.type,
    title: it.title ?? '',
    points: it.points ?? 100,
    payload: clone(it.payload ?? {}),
  }
}

function closeEditor() {
  if (liveTimer) clearTimeout(liveTimer)
  livePending.value = false
  lastAutoJson = ''
  editing.value = null
  previewAnswer.value = undefined
  previewVerdict.value = null
}

/** 编辑器里改了阶段时，让题目列表跟着切过去，避免"存到看不见的阶段" */
function syncStageFromEditor() {
  if (editing.value && editing.value.mode === 'new') activeStage.value = editing.value.stage
}

async function runPreview() {
  const e = editing.value
  if (!e) return
  previewing.value = true
  try {
    previewVerdict.value = await previewAdminItem(
      courseId.value,
      e.typeId,
      clone(e.payload ?? {}),
      clone(previewAnswer.value)
    )
  } catch (err) {
    notify(errText(err), 'err')
  } finally {
    previewing.value = false
  }
}

// ---------- 实时预览：切换题型 / 编辑内容时右侧自动判分 ----------
let liveTimer: ReturnType<typeof setTimeout> | null = null
const livePending = ref(false)
const liveDebounceMs = 450
let lastAutoJson = ''
function scheduleLivePreview() {
  if (!editing.value) return
  if (liveTimer) clearTimeout(liveTimer)
  livePending.value = true
  liveTimer = setTimeout(() => {
    livePending.value = false
    if (previewing.value) return
    runLiveJudge()
  }, liveDebounceMs)
}
async function runLiveJudge() {
  const e = editing.value
  if (!e) return
  previewing.value = true
  try {
    const tag = JSON.stringify([e.typeId, e.title, e.points, e.payload, previewAnswer.value])
    if (tag === lastAutoJson && previewVerdict.value) return
    lastAutoJson = tag
    previewVerdict.value = await previewAdminItem(
      courseId.value,
      e.typeId,
      clone(e.payload ?? {}),
      clone(previewAnswer.value)
    )
  } catch (err) {
    // 内容未填完（如还没设答案）属正常：保留展示，不报错
    previewVerdict.value = null
  } finally {
    previewing.value = false
  }
}
watch(
  () => [editing.value?.typeId, editing.value?.title, editing.value?.points, editing.value?.payload, previewAnswer.value],
  () => scheduleLivePreview(),
  { deep: true }
)

async function commitEdit() {
  const e = editing.value
  if (!e) return
  if (!e.itemId.trim()) {
    notify('题目 id 不能为空', 'err')
    return
  }

  saving.value = true
  try {
    const item: QuestionItem = {
      id: e.itemId.trim(),
      type: e.typeId,
      title: e.title,
      points: e.points,
      payload: clone(e.payload ?? {}),
    }
    if (e.mode === 'new') {
      await addItem(courseId.value, selectedTaskId.value, e.stage, item)
    } else {
      // 编辑：先把题目从原阶段摘出来，再按当前选择的阶段放回去（支持跨阶段移动）
      const stages = clone(stagesDraft.value)
      let found: QuestionItem | null = null
      for (const st of stages) {
        const list = st.items ?? []
        const idx = list.findIndex((x) => x.id === item.id)
        if (idx >= 0) {
          found = list[idx]
          list.splice(idx, 1)
        }
      }
      if (!found) {
        notify('未找到要修改的题目', 'err')
        saving.value = false
        return
      }
      const target = found
      target.type = item.type
      target.title = item.title
      target.points = item.points
      target.payload = item.payload

      let dest = stages.find((s) => s.stage === e.stage)
      if (!dest) {
        dest = { stage: e.stage, title: `阶段 ${e.stage + 1}`, description: '', items: [] }
        stages.push(dest)
        stages.sort((a, b) => a.stage - b.stage)
      }
      if (!dest.items) dest.items = []
      dest.items.push(target)

      await saveStages(courseId.value, selectedTaskId.value, stages)
    }
    await refresh('items')
    closeEditor()
    notify(e.mode === 'new' ? '题目已新增' : '题目已保存')
  } catch (err) {
    notify(errText(err), 'err')
  } finally {
    saving.value = false
  }
}

/** 草稿 ↔ 发布：只改 draft 标记，题目内容不动（保存后学生端才会看到/看不到） */
function toggleDraft(it: QuestionItem) {
  it.draft = !it.draft
  notify(it.draft ? '已转为草稿（记得保存）：学生端不再下发这道题' : '已改为发布（记得保存）：学生端会看到这道题')
}

// --------------------------------------------------------------------------
// ⑥b 教学闭环：难点题 → 变式题
// --------------------------------------------------------------------------

const hard = ref<{ loading: boolean; available: boolean; items: HardItem[]; reason?: string }>({
  loading: false, available: false, items: [],
})

async function loadHardItems() {
  hard.value = { ...hard.value, loading: true }
  try {
    const res = await getHardItems(courseId.value, 10)
    hard.value = {
      loading: false,
      available: !!res.available,
      items: res.items ?? [],
      reason: res.reason,
    }
  } catch (e) {
    hard.value = { loading: false, available: false, items: [], reason: errText(e) }
  }
}

/** 跳到题目编辑面板并定位到这道题（"看原题"） */
function jumpToItem(h: HardItem) {
  switchTab('items')
  selectedTaskId.value = h.task_id
  activeStage.value = h.stage
  syncStages()
  nextTick(() => {
    const it = currentItems.value.find((x) => x.id === h.item_id)
    if (it) editExisting(it)
    else notify('这道题已经不在题库里了（可能被删或改过 id）', 'err')
  })
}

/** 一键出变式题：带上这道题的知识点 + 同题型 + 同阶段，走已有的出题 / 审核通路 */
async function variantOf(h: HardItem) {
  if (!h.node_names?.length) {
    notify('这道题所在任务没有绑定知识点，无法定点出变式题', 'err')
    return
  }
  switchTab('items')
  selectedTaskId.value = h.task_id
  activeStage.value = h.stage
  syncStages()
  gen.value.knowledgePoint = h.node_names[0]
  gen.value.typeId = h.type
  gen.value.count = Math.max(2, gen.value.count || 3)
  gen.value.extraHint =
    `学生在这道题上错得最多（${h.wrong}/${h.attempts} 人没做对，均分 ${h.avg_score}）。` +
    `请出一道同一知识点、同一题型、但换个情境或换个问法的变式题；原题题干：${(h.stem || '').slice(0, 120)}`
  gen.value.targetStage = h.stage
  await nextTick()
  notify(`正在按「${h.node_names[0]}」出变式题…`)
  await runGenerate()
}

// --------------------------------------------------------------------------
// ⑦ 草稿待审（§8-6：批量出题的成本很低，但"审核必须有人"）
// --------------------------------------------------------------------------

type DraftHit = { taskId: string; taskName: string; stage: number; item: QuestionItem }

/** 全课程的草稿题（含还没发布的智能体产出），按关卡/任务顺序列出 */
const draftHits = computed<DraftHit[]>(() => {
  const out: DraftHit[] = []
  const stagesMap = ((pack.value as any)?.stages ?? {}) as Record<string, StageDef[]>
  for (const lv of (pack.value as any)?.levels ?? []) {
    for (const t of lv.tasks ?? []) {
      for (const st of stagesMap[t.id] ?? []) {
        for (const it of st.items ?? []) {
          if (it.draft) out.push({ taskId: t.id, taskName: t.name || t.id, stage: st.stage, item: it })
        }
      }
    }
  }
  return out
})
const draftCount = computed(() => draftHits.value.length)

/** 题干摘要：审核队列里得看得见题目本身，只列 id 等于让人盲审 */
function stemOf(it: QuestionItem): string {
  const p2 = it.payload ?? {}
  const raw = p2.stem || p2.question || p2.prompt || p2.description || ''
  return String(raw).replace(/\s+/g, ' ').slice(0, 160) || '（该题型没有 stem 字段，点「审阅 / 改写」看全文）'
}

async function reloadDrafts() {
  try {
    // 只重取 pack：不动各面板的**未保存草稿**，免得老师审题时把别的改动冲掉
    pack.value = await getAdminPack(courseId.value)
    notify(draftCount.value ? `待审 ${draftCount.value} 道` : '待审队列是空的')
  } catch (e) {
    notify(errText(e), 'err')
  }
}

/** 通过审核 = 去掉 draft 标记并保存该任务的阶段（复用"整体替换某任务阶段"的通路） */
async function approveDraft(hit: DraftHit, quiet = false) {
  const stages = clone((((pack.value as any)?.stages ?? {}) as Record<string, StageDef[]>)[hit.taskId] ?? [])
  let hitOne = false
  for (const st of stages) {
    for (const it of st.items ?? []) {
      if (it.id === hit.item.id) { it.draft = false; hitOne = true }
    }
  }
  if (!hitOne) return
  saving.value = true
  try {
    // 走批量接口：一次读改写，不用把整个任务的阶段全量 PUT 回去
    await approveDrafts(courseId.value, [hit.item.id])
    if (!quiet) notify(`已通过「${hit.item.title || hit.item.id}」，学生端现在能看到这道题`)
    await refresh()
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

/** 全部通过：按任务分组保存，避免一个任务被整段替换多次 */
async function approveAllDrafts() {
  const ids = draftHits.value.map((h) => h.item.id)
  if (!ids.length) return
  saving.value = true
  try {
    // 一次请求放行全部（原来按任务分组，每个任务一次全量 PUT）
    const res = await approveDrafts(courseId.value, ids)
    await refresh()
    notify(`已通过 ${res.approved} 道题目`)
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

async function discardDraft(hit: DraftHit) {
  if (!window.confirm(`确定删掉草稿「${hit.item.title || hit.item.id}」？`)) return
  saving.value = true
  try {
    await deleteItem(courseId.value, hit.item.id)
    await refresh()
    notify('草稿已删除')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

/** 跳到题目编辑面板并打开这道题 —— 审阅要能改：AI 出的题常常只差一个答案或解析 */
function editDraft(hit: DraftHit) {
  switchTab('items')
  selectedTaskId.value = hit.taskId
  activeStage.value = hit.stage
  syncStages()
  nextTick(() => editExisting(hit.item))
}

function removeItem(it: QuestionItem) {
  if (!window.confirm(`删除题目「${it.title || it.id}」？\n\n学生将看不到它、也不再判分，但历史作答会保留，之后可以恢复。`)) return
  // 和删关卡/任务/阶段保持一致：只改本地草稿，点「保存阶段结构」才落盘。
  const stages = clone(stagesDraft.value)
  let hit = false
  for (const st of stages) {
    const list = st.items ?? []
    const idx = list.findIndex((x) => x.id === it.id)
    if (idx >= 0) {
      list.splice(idx, 1)
      hit = true
      break
    }
  }
  if (!hit) return
  stagesDraft.value = stages
  notify('已标记删除 —— 点「保存阶段结构」后生效；学生看不到它，历史作答仍保留，可随时恢复')
}

/** 恢复被软删除的题目 */
async function restoreItem(it: QuestionItem) {
  try {
    await restoreAdminItem(courseId.value, it.id)
    notify(`已恢复题目「${it.title || it.id}」`)
    await reloadPack()
  } catch (e: any) {
    notify(errText(e), 'err')
  }
}

function addStage() {
  if (!selectedTaskId.value) {
    notify('请先选择任务', 'err')
    return
  }
  const used = stagesDraft.value.map((s) => s.stage)
  const next = used.length ? Math.max(...used) + 1 : 0
  stagesDraft.value.push({ stage: next, title: `阶段 ${next + 1}`, description: '', items: [] })
  activeStage.value = next
  notify('已新增阶段，别忘了点「保存阶段结构」')
}

function removeStage(stage: number) {
  if (!window.confirm(`确定删除阶段 ${stage + 1} 及其全部题目？`)) return
  stagesDraft.value = stagesDraft.value.filter((s) => s.stage !== stage)
  const tabs = stageTabs.value
  if (!tabs.some((s) => s.stage === activeStage.value)) {
    activeStage.value = tabs.length ? tabs[0].stage : 0
  }
  notify('已从草稿移除，点「保存阶段结构」生效')
}

async function doSaveStages() {
  if (!selectedTaskId.value) return
  saving.value = true
  try {
    await saveStages(courseId.value, selectedTaskId.value, clone(stagesDraft.value))
    await refresh('items')
    notify('阶段结构已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

// -------------------------- 智能体出题 --------------------------

const gen = ref({
  open: false,
  loading: false,
  knowledgePoint: '',
  typeId: 'choice',
  count: 3,
  difficulty: 3,
  extraHint: '',
  targetStage: 0,
  /** 候选多了以后先按题型收窄（'' = 全部） */
  filterType: '',
  /** 批量分值：应用到已勾选的候选 */
  bulkPoints: 100,
  items: [] as GeneratedItem[],
  picked: [] as boolean[],
  rejected: [] as { title?: string; problems?: string[] }[],
})

const pickedCount = computed(() => gen.value.picked.filter(Boolean).length)

/** 候选里出现过哪些题型（带数量），用于"只看某题型"的筛选条 */
const genTypes = computed(() => {
  const m = new Map<string, number>()
  for (const it of gen.value.items) m.set(it.type, (m.get(it.type) ?? 0) + 1)
  return [...m.entries()].map(([type, n]) => ({ type, n }))
})
/** 过滤后的候选；**带上原始下标** —— 勾选状态 gen.picked 是按原始下标存的，
    过滤后如果直接用渲染下标，勾选会串位（勾了 A 结果选中 B）。 */
const genVisible = computed(() =>
  gen.value.items
    .map((it, i) => ({ it, i }))
    .filter((row) => !gen.value.filterType || row.it.type === gen.value.filterType)
)

function pickFiltered(v: boolean) {
  const next = [...gen.value.picked]
  for (const row of genVisible.value) next[row.i] = v
  gen.value.picked = next
}

/** 批量改分值：只改已勾选的（改成 0 分或者漏改都会让分数对不上，这里做下限保护） */
function applyBulkPoints() {
  const pts = Math.max(1, Math.round(Number(gen.value.bulkPoints) || 100))
  let n = 0
  gen.value.items.forEach((it, i) => {
    if (gen.value.picked[i]) { it.points = pts; n++ }
  })
  notify(n ? `已把 ${n} 道候选改为 ${pts} 分` : '还没有勾选任何候选', n ? 'ok' : 'err')
}

async function runGenerate() {
  if (!selectedTaskId.value) {
    notify('请先选择任务', 'err')
    return
  }
  const ty = typeMeta(gen.value.typeId)
  if (!ty) {
    notify('请先选择题型', 'err')
    return
  }
  gen.value.loading = true
  try {
    const res = await agentGenerateItems(courseId.value, {
      task_id: selectedTaskId.value,
      knowledge_point: gen.value.knowledgePoint,
      type_id: gen.value.typeId,
      count: gen.value.count,
      difficulty: gen.value.difficulty,
      extra_hint: gen.value.extraHint,
      apply: false,
    })
    gen.value.items = (res.items ?? []).map((it) => ({ ...it, payload: it.payload ?? {} }))
    gen.value.picked = gen.value.items.map(() => true)
    gen.value.rejected = res.rejected ?? []
    // 回填到当前阶段；当前阶段不在列表里就落第一个，避免下拉框显示空白
    const stagesNow = stageTabs.value
    gen.value.targetStage = stagesNow.some((s) => s.stage === activeStage.value)
      ? activeStage.value
      : (stagesNow[0]?.stage ?? 0)
    gen.value.open = true
    if (!gen.value.items.length) notify('智能体没有产出可用题目', 'err')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    gen.value.loading = false
  }
}

function pickAll(v: boolean) {
  gen.value.picked = gen.value.items.map(() => v)
}

/** 老师挑选（并可编辑）后写入：逐题调用 POST /tasks/{taskId}/items
     `asDraft=true` 时写成 draft 状态 —— 学生看不到、不判分、也不参与"阶段是否做完"，
     老师审完在题目卡上点「发布」即可（§8-5：候选不再"选中即入库"）。 */
async function commitGenerated(asDraft = false) {
  if (!selectedTaskId.value) return
  const chosen = gen.value.items.filter((_, i) => gen.value.picked[i])
  if (!chosen.length) return
  saving.value = true
  try {
    for (const it of chosen) {
      const item: QuestionItem = {
        id: nextItemId(selectedTaskId.value, gen.value.targetStage),
        type: it.type,
        title: it.title ?? '',
        points: Math.max(1, Math.round(Number(it.points) || 100)),
        payload: clone(it.payload ?? {}),
        draft: asDraft,
      }
      await addItem(courseId.value, selectedTaskId.value, gen.value.targetStage, item)
    }
    await refresh('items')
    gen.value.open = false
    notify(asDraft
      ? `已存 ${chosen.length} 道草稿 —— 去「草稿待审」点『通过』才会到学生端`
      : `已发布 ${chosen.length} 道 —— 学生端刷新即可看到`)
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}



// --------------------------------------------------------------------------
// ③ 能力维度
// --------------------------------------------------------------------------

function addDim() {
  dimsDraft.value.push({ id: '', name: '', desc: '' })
}

function removeDim(i: number) {
  const d = dimsDraft.value[i]
  if (!d) return
  if (!window.confirm(`确定删除能力维度「${d.name || d.id}」？权重与 5C 门槛中的引用会被同步清理。`)) return
  dimsDraft.value.splice(i, 1)
}

function validateDims(): string | null {
  const seen = new Set<string>()
  for (const d of dimsDraft.value) {
    const id = (d.id || '').trim()
    if (!id) return '能力维度 id 不能为空'
    if (!/^[A-Za-z0-9_-]+$/.test(id)) return `维度 id 只能包含字母、数字、下划线或连字符：${id}`
    if (seen.has(id)) return `维度 id 重复：${id}`
    seen.add(id)
    if (!d.name?.trim()) return `维度 ${id} 需要填写中文名`
  }
  return null
}

async function doSaveDims() {
  const problem = validateDims()
  if (problem) {
    notify(problem, 'err')
    return
  }
  saving.value = true
  try {
    await saveAbilityDims(
      courseId.value,
      dimsDraft.value.map((d) => ({ ...d, id: d.id.trim(), name: (d.name || '').trim() }))
    )
    await refresh('ability')
    notify('能力维度已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

function matrixValue(tid: string, did: string): number | string {
  const v = matrixDraft.value[tid]?.[did]
  return v === undefined ? '' : v
}

function setMatrix(tid: string, did: string, e: Event) {
  const raw = (e.target as HTMLInputElement).value
  if (!matrixDraft.value[tid]) matrixDraft.value[tid] = {}
  if (raw === '') {
    delete matrixDraft.value[tid][did]
    return
  }
  const n = Number(raw)
  if (Number.isNaN(n)) return
  matrixDraft.value[tid][did] = Math.max(0, Math.min(1, n))
}

function rowSum(tid: string): number {
  const row = matrixDraft.value[tid] ?? {}
  return Object.values(row).reduce((a, b) => a + Number(b || 0), 0)
}

function rowSumClass(tid: string): string {
  const s = rowSum(tid)
  if (s <= 0) return 'sum-empty'
  return Math.abs(s - 1) <= 0.05 ? 'sum-ok' : 'sum-warn'
}

async function doSaveMatrix() {
  const dimIds = new Set(dimsDraft.value.map((d) => (d.id || '').trim()).filter(Boolean))
  const clean: TaskAbilityMap = {}
  for (const t of packTasks.value) {
    const row = matrixDraft.value[t.id] ?? {}
    const entries = Object.entries(row).filter(([k, v]) => dimIds.has(k) && Number(v) > 0)
    if (!entries.length) continue
    clean[t.id] = Object.fromEntries(entries.map(([k, v]) => [k, Number(v)]))
  }
  saving.value = true
  try {
    await saveTaskAbility(courseId.value, clean)
    await refresh('ability')
    notify('权重矩阵已保存（后端已自动归一化）')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

// -------------------------- 智能体拆分维度 --------------------------

const split = ref({
  loading: false,
  maxDims: 6,
  proposal: null as AbilitySplitProposal | null,
})

async function runSplit() {
  split.value.loading = true
  try {
    const res = await agentAbilitySplit(courseId.value, split.value.maxDims, false)
    split.value.proposal = res.proposal ?? null
    if (!split.value.proposal?.dims?.length) {
      notify('智能体未返回有效的维度建议', 'err')
      return
    }
    modal.value = {
      kind: 'split',
      title: '智能体能力维度建议（未落盘）',
      note: split.value.proposal.rationale || '',
    }
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    split.value.loading = false
  }
}

async function applySplit() {
  saving.value = true
  try {
    await agentAbilitySplit(courseId.value, split.value.maxDims, true)
    await refresh('ability')
    closeModal()
    notify('智能体建议的维度与权重已写入')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

// --------------------------------------------------------------------------
// ⑦ 5C 审核
// --------------------------------------------------------------------------

const research = ref({
  loading: false,
  proposal: [] as OutcomeProposal[],
  notes: '',
  validation: null as OutcomeValidation | null,
  dropped: [] as { title?: string; reason?: string }[],
})

const importText = ref('')
const requireSources = ref(true)

function outcomesOfCat(cat: string): OutcomeItem[] {
  return outcomesDraft.value.filter((o) => o.category === cat)
}

function outcomeUrls(o: OutcomeItem): string[] {
  return o.provenance?.source_urls ?? []
}

function outcomeConfidence(o: OutcomeItem): Confidence {
  return (o.provenance?.confidence as Confidence) || 'medium'
}

function confClass(c: Confidence | string): string {
  if (c === 'high') return 'conf-high'
  if (c === 'low') return 'conf-low'
  return 'conf-medium'
}

function addOutcome() {
  const first = dimsDraft.value[0]?.id
  outcomesDraft.value.push({
    id: `${activeCat.value}-${Date.now().toString(36)}`,
    category: activeCat.value,
    title: '新目标条目',
    desc: '',
    meta: '',
    requirements: first ? { [first]: 60 } : {},
    weights: first ? { [first]: 1 } : {},
    provenance: null,
  })
}

function removeOutcome(o: OutcomeItem) {
  if (!window.confirm(`确定删除「${o.title}」？`)) return
  const i = outcomesDraft.value.indexOf(o)
  if (i >= 0) outcomesDraft.value.splice(i, 1)
}

function setReq(o: OutcomeItem, did: string, e: Event) {
  const raw = (e.target as HTMLInputElement).value
  if (!o.requirements) o.requirements = {}
  if (raw === '') {
    delete o.requirements[did]
    return
  }
  const n = Number(raw)
  if (Number.isNaN(n)) return
  o.requirements[did] = Math.max(0, Math.min(100, Math.round(n)))
}

function setWeight(o: OutcomeItem, did: string, e: Event) {
  const raw = (e.target as HTMLInputElement).value
  if (!o.weights) o.weights = {}
  if (raw === '') {
    delete o.weights[did]
    return
  }
  const n = Number(raw)
  if (Number.isNaN(n)) return
  o.weights[did] = Math.max(0.05, Math.min(3, n))
}

async function doSaveOutcomes() {
  const dimIds = new Set(dimsDraft.value.map((d) => d.id))
  for (const o of outcomesDraft.value) {
    if (!o.requirements || !Object.keys(o.requirements).length) {
      notify(`条目「${o.title}」至少需要一个能力门槛`, 'err')
      return
    }
    const unknown = [...Object.keys(o.requirements), ...Object.keys(o.weights || {})].filter(
      (k) => !dimIds.has(k)
    )
    if (unknown.length) {
      notify(`条目「${o.title}」引用了不存在的维度：${unknown.join('、')}`, 'err')
      return
    }
  }
  saving.value = true
  try {
    await saveOutcomes(courseId.value, clone(outcomesDraft.value))
    await refresh('outcomes')
    notify('5C 目标库已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

async function doSaveCategories() {
  saving.value = true
  try {
    await saveCategories(courseId.value, clone(categoriesDraft.value))
    await refresh('outcomes')
    notify('分类元数据已保存')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

async function runResearch() {
  research.value.loading = true
  try {
    const res = await agentOutcomeResearch(courseId.value, 4, false)
    research.value.proposal = res.proposal ?? []
    research.value.notes = res.notes ?? ''
    research.value.validation = res.validation ?? null
    research.value.dropped = []
    modal.value = {
      kind: 'outcome',
      title: '联网探查 5C 建议（未落盘）',
      note: '',
    }
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    research.value.loading = false
  }
}

async function applyResearch() {
  saving.value = true
  try {
    await agentOutcomeResearch(courseId.value, 4, true)
    await refresh('outcomes')
    closeModal()
    notify('5C 条目已写入')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

function openImport() {
  research.value.proposal = []
  research.value.dropped = []
  research.value.validation = null
  modal.value = { kind: 'import', title: '导入 5C JSON', note: '' }
}

async function runImport() {
  let parsed: any
  try {
    parsed = JSON.parse(importText.value || '{}')
  } catch {
    notify('JSON 解析失败，请检查格式', 'err')
    return
  }
  const items = Array.isArray(parsed) ? parsed : parsed.items
  if (!Array.isArray(items) || !items.length) {
    notify('未找到 items 数组', 'err')
    return
  }
  research.value.loading = true
  try {
    const res = await agentOutcomeImport(courseId.value, {
      subject: courseForm.value.name || courseId.value,
      items,
      research_date: new Date().toISOString().slice(0, 10),
      require_sources: requireSources.value,
      apply: false,
    })
    research.value.proposal = res.proposal ?? []
    research.value.validation = res.validation ?? null
    research.value.dropped = res.dropped ?? []
    research.value.notes = ''
    if (!research.value.proposal.length) notify('没有可导入的条目', 'err')
    else modal.value = { kind: 'import', title: '导入映射结果（未落盘）', note: '' }
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    research.value.loading = false
  }
}

async function applyImport() {
  let parsed: any
  try {
    parsed = JSON.parse(importText.value || '{}')
  } catch {
    notify('JSON 解析失败', 'err')
    return
  }
  const items = Array.isArray(parsed) ? parsed : parsed.items
  if (!Array.isArray(items) || !items.length) {
    notify('未找到 items 数组', 'err')
    return
  }
  saving.value = true
  try {
    await agentOutcomeImport(courseId.value, {
      subject: courseForm.value.name || courseId.value,
      items,
      research_date: new Date().toISOString().slice(0, 10),
      require_sources: requireSources.value,
      apply: true,
    })
    await refresh('outcomes')
    closeModal()
    notify('5C 条目已导入')
  } catch (e) {
    notify(errText(e), 'err')
  } finally {
    saving.value = false
  }
}

// --------------------------------------------------------------------------
// 弹窗
// --------------------------------------------------------------------------

const modal = ref<{ kind: 'split' | 'outcome' | 'import'; title: string; note: string } | null>(null)

function closeModal() {
  modal.value = null
}

// --------------------------------------------------------------------------
// ⑧ 学情总览
// --------------------------------------------------------------------------

const gradebook = ref<{ loading: boolean; data: Gradebook | null }>({ loading: false, data: null })

/** 学情总览的班级筛选（空 = 全量） */
const gradebookClassId = ref<string>('')
const myClasses = ref<TeacherClass[]>([])

function onGradebookClassChange(e: Event) {
  gradebookClassId.value = (e.target as HTMLSelectElement).value
  void loadGradebook()
}

async function loadGradebook() {
  void loadHardItems()
  gradebook.value.loading = true
  try {
    gradebook.value.data = await getGradebook(
      courseId.value,
      gradebookClassId.value ? Number(gradebookClassId.value) : undefined
    )
  } catch (e) {
    gradebook.value.data = {
      available: false,
      reason: errText(e),
      students: [],
    }
  } finally {
    gradebook.value.loading = false
  }
}
</script>

<style scoped>
/* ================= 布局 ================= */
.admin-view {
  display: flex;
  height: 100vh;
  min-height: 100vh;
  background: var(--meta-bg, #FFFFFF);
  color: var(--meta-text, #111827);
  font-family: Inter, 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei UI', sans-serif;
  position: relative;
}

.ad-side {
  width: 232px;
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 14px;
  border-right: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
  background: rgba(255, 255, 255, 0.72);
  overflow-y: auto;
}

.ad-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}
.ad-brand-icon { font-size: 24px; }
.ad-brand-txt { min-width: 0; }
.ad-brand-title { font-size: 15px; font-weight: 700; color: var(--meta-cyan, #111827); display: flex; align-items: baseline; gap: 8px; }
/* 品牌区右侧的「← 门户」：轻量文字链接，和标题同一行，不挤压下面的副标题 */
.ad-brand-home {
  margin-left: auto;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.2px;
  white-space: nowrap;
  text-decoration: none;
  color: var(--meta-text-dim, #6B7280);
  padding: 2px 6px;
  border-radius: 5px;
  transition: color 0.16s ease, background 0.16s ease;
}
.ad-brand-home:hover { color: var(--meta-cyan, #0E7490); background: rgba(16, 185, 129, 0.1); }
.ad-brand-sub { font-size: 12px; color: var(--meta-text-dim, #6B7280); opacity: 0.8; }

.ad-side-label { font-size: 12px; color: var(--meta-text-dim, #6B7280); }

.ad-nav { display: flex; flex-direction: column; gap: 4px; margin-top: 6px; flex: 1; }
.ad-nav-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.72);
  color: var(--meta-text, #111827);
  font-size: 13px;
  cursor: pointer;
  text-align: left;
}
.ad-nav-item:hover { border-color: rgba(16, 185, 129, 0.4); }
.ad-nav-item.active {
  border-color: var(--meta-cyan, #111827);
  background: rgba(16, 185, 129, 0.13);
  color: var(--meta-cyan, #111827);
  font-weight: 600;
}
/* 备课流程的步骤号：让"先做什么后做什么"一眼可见 */
.ad-nav-caption {
  font-size: 12px;
  letter-spacing: 0.4px;
  color: var(--ad-dim, #6B7280);
  padding: 2px 4px 3px;
}
.ad-nav-no {
  flex: 0 0 auto;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  border: 1px solid var(--ad-line, rgba(16, 185, 129, 0.22));
  background: #fff;
  color: var(--ad-dim, #6B7280);
}
.ad-nav-item.active .ad-nav-no {
  background: var(--ad-cyan, #0E7490);
  border-color: var(--ad-cyan, #0E7490);
  color: #fff;
}
.ad-nav-item:disabled .ad-nav-no { opacity: 0.5; }
.ad-nav-icon {
  flex: 0 0 auto;
  color: currentColor;
  opacity: 0.72;
}
.ad-nav-item.active .ad-nav-icon { opacity: 1; }
.ad-nav-label { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ad-nav-icon { font-size: 15px; }

.ad-side-foot { display: flex; flex-direction: column; gap: 7px; margin-top: 10px; align-items: stretch; }
/* 「重新加载」也做成和旁边两个链接一样的文字样式，三行不再一个胶囊一个白块 */
.ad-link-btn {
  background: none;
  border: none;
  padding: 0;
  text-align: left;
  cursor: pointer;
  font-family: inherit;
}
.ad-link-btn:disabled { opacity: 0.5; cursor: default; }

.ad-main { flex: 1; min-width: 0; overflow-y: auto; padding: 20px 24px 60px; }

/* ================= 通用件 ================= */
.ad-select,
.ad-input {
  width: 100%;
  box-sizing: border-box;
  padding: 7px 10px;
  border-radius: 6px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.72);
  color: var(--meta-text, #111827);
  font-size: 13px;
  font-family: inherit;
  outline: none;
}
.ad-input:focus,
.ad-select:focus {
  border-color: var(--meta-cyan, #111827);
  box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.12);
}
.ad-input:disabled { opacity: 0.55; cursor: not-allowed; }
.ad-input-sm { padding: 5px 8px; font-size: 12px; }
.ad-input-num { width: 76px; text-align: right; }
.ad-textarea { resize: vertical; line-height: 1.6; }
.ad-code { font-family: 'Cascadia Code', Consolas, monospace; font-size: 12px; }

.ad-btn,
.ad-btn-ghost,
.ad-btn-sm {
  border-radius: 6px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.35));
  background: rgba(16, 185, 129, 0.12);
  color: var(--meta-cyan, #111827);
  cursor: pointer;
  font-family: inherit;
}
.ad-btn { padding: 7px 16px; font-size: 13px; }
.ad-btn-ghost { padding: 7px 14px; font-size: 13px; background: transparent; }
.ad-btn-sm { padding: 4px 9px; font-size: 12px; background: transparent; }
.ad-btn:hover, .ad-btn-ghost:hover, .ad-btn-sm:hover { background: rgba(16, 185, 129, 0.2); }
.ad-btn:disabled, .ad-btn-ghost:disabled, .ad-btn-sm:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
/* 危险操作：#f87171 在白底上对比度不够（约 2.6:1），换成 red-600 才读得清 */
.ad-btn-sm.ad-danger { color: #DC2626; border-color: rgba(220, 38, 38, 0.42); background: rgba(220, 38, 38, 0.04); }
.ad-btn-sm.ad-danger:hover { background: rgba(220, 38, 38, 0.1); border-color: rgba(220, 38, 38, 0.7); }

.ad-link-strong {
  color: #0f766e;
  font-weight: 600;
}
.ad-link { font-size: 12px; color: var(--meta-cyan, #111827); text-decoration: none; }
.ad-link:hover { text-decoration: underline; }

.ad-h2 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; margin: 0 0 8px; color: var(--meta-text, #0F172A); }
.ad-h3 { font-size: 16px; font-weight: 650; letter-spacing: -0.005em; margin: 0; color: var(--meta-text, #0F172A); }
.ad-h4 { font-size: 13px; font-weight: 600; margin: 16px 0 8px; color: var(--meta-text-dim, #5B7183); }
.ad-hint { font-size: 12px; color: var(--meta-text-dim, #6B7280); opacity: 0.85; margin: 4px 0 12px; line-height: 1.6; }
.ad-hint code, .ad-code { color: var(--meta-cyan, #111827); }

.ad-panel { max-width: 1280px; }

.ad-card {
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
  border-radius: 10px;
  background: var(--meta-panel, rgba(255, 255, 255, 0.72));
  padding: 14px 16px;
  margin-bottom: 14px;
}
.ad-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.ad-grid2 { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 14px; }

.ad-field { display: flex; flex-direction: column; gap: 5px; margin-bottom: 10px; }
.ad-field-row { display: flex; flex-direction: row; gap: 12px; flex-wrap: wrap; align-items: flex-end; }
.ad-field-row > div { flex: 1; min-width: 160px; }
.ad-field-row .ad-field-tiny { flex: none; width: 100px; min-width: 100px; }
.ad-label { font-size: 12px; font-weight: 600; color: var(--meta-text-dim, #6B7280); }

.ad-actions { display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap; align-items: center; }
.ad-actions-left { justify-content: flex-start; }
.ad-actions-inline { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.ad-spacer { flex: 1; }

.ad-toolbar {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 14px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
  background: rgba(255, 255, 255, 0.72);
}
.ad-toolbar .ad-select { width: auto; min-width: 220px; }
.ad-toolbar .ad-label { flex: none; }

.ad-state { padding: 40px; text-align: center; color: var(--meta-text-dim, #6B7280); }
.ad-state-error { color: #B91C1C; }
.ad-state-msg { margin-bottom: 12px; }

.ad-stats { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 10px; margin-bottom: 6px; }
.ad-stat {
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.2));
  border-radius: 8px;
  padding: 10px;
  text-align: center;
  background: rgba(255, 255, 255, 0.72);
}
.ad-stat-num { display: block; font-size: 20px; font-weight: 700; color: var(--meta-cyan, #111827); }
.ad-stat-label { font-size: 12px; color: var(--meta-text-dim, #6B7280); }

.ad-chips { display: flex; gap: 8px; flex-wrap: wrap; }
.ad-chip {
  font-size: 12px;
  padding: 2px 9px;
  border-radius: 999px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.35));
  color: var(--meta-text-dim, #6B7280);
  white-space: nowrap;
}

.ad-theme-row { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 10px; }
.ad-theme-item { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--meta-text-dim, #6B7280); }
.ad-color { width: 34px; height: 24px; border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3)); border-radius: 4px; background: transparent; padding: 0; cursor: pointer; }
.ad-theme-code { font-size: 12px; opacity: 0.7; }

/* ================= 关卡 ================= */
.ad-level { padding-top: 12px; }
.ad-level-head { display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap; margin-bottom: 10px; }
.ad-level-badge {
  width: 46px;
  height: 46px;
  flex: none;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 14px;
  color: #fff;
}
.ad-level-fields { display: flex; gap: 10px; flex-wrap: wrap; flex: 1; }
.ad-field-mini { width: 130px; min-width: 110px; margin-bottom: 0; }
.ad-level-tools { display: flex; gap: 5px; }

/* ================= 表格 ================= */
.ad-table-wrap { overflow-x: auto; margin-bottom: 10px; }
.ad-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.ad-table th,
.ad-table td {
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.18));
  padding: 5px 7px;
  text-align: left;
  vertical-align: middle;
}
.ad-table th {
  background: rgba(16, 185, 129, 0.08);
  color: var(--meta-text-dim, #6B7280);
  font-weight: 600;
  font-size: 12px;
  white-space: nowrap;
}
.ad-td-tools { white-space: nowrap; }
.ad-td-tools .ad-btn-sm { margin-right: 4px; }
/* 知识点树形表格：子行缩进 + 分支符，父行（有子）名字加粗 */
.ad-node-name { white-space: nowrap; }
.ad-node-branch { margin-right: 4px; color: var(--meta-text-dim, #6B7280); }
tr.ad-node-child td { background: rgba(0, 0, 0, 0.02); }
.ad-score { color: var(--meta-cyan, #111827); font-weight: 700; }

.ad-matrix td { text-align: center; }
.ad-matrix-task { text-align: left !important; white-space: nowrap; }
.ad-matrix-sum { font-weight: 700; text-align: center; }
.sum-ok { color: #6B7280; }
.sum-warn { color: var(--meta-gold, #6B7280); }
.sum-empty { color: rgba(107, 138, 130, 0.45); }

/* ================= 题目 ================= */
.ad-stage-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.ad-stage-tab {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 13px;
  border-radius: 999px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.72);
  color: var(--meta-text, #111827);
  font-size: 12px;
  cursor: pointer;
}
.ad-stage-tab.active { border-color: var(--meta-cyan, #111827); background: rgba(16, 185, 129, 0.14); }
.ad-stage-count {
  font-size: 12px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(16, 185, 129, 0.2);
}
.ad-stage-del { flex: none; }

.ad-item-list { display: flex; flex-direction: column; gap: 8px; margin-bottom: 14px; }
/* 候选抽屉：题型筛选 / 批量分值 / 草稿 */
.ad-gen-tools { margin-top: 6px; padding-top: 8px; border-top: 1px dashed rgba(107, 138, 130, 0.25); }
.ad-chip-btn {
  cursor: pointer; border: 1px solid rgba(107, 138, 130, 0.35);
  background: transparent; color: #6B7280;
}
.ad-chip-btn.on { background: rgba(16, 185, 129, 0.18); border-color: rgba(16, 185, 129, 0.55); color: #111827; }
.ad-chip-dead {
  background: rgba(107, 114, 128, 0.12);
  border-color: rgba(107, 114, 128, 0.35);
  color: #4B5563;
  text-decoration: line-through;
}
.ad-chip-draft { background: rgba(245, 158, 11, 0.16); border-color: rgba(245, 158, 11, 0.5); color: #6B7280; }
.ad-chip-prov { opacity: 0.75; font-size: 12px; }
.ad-nav-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ef4444;
  flex: 0 0 auto;
  box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.15);
}
.ad-nav-badge {
  margin-left: auto; min-width: 18px; padding: 0 5px; border-radius: 999px;
  background: rgba(245, 158, 11, 0.9); color: #FFFFFF; font-size: 12px; font-weight: 700; text-align: center;
}
.ad-hard-row {
  display: flex; gap: 12px; align-items: flex-start; justify-content: space-between;
  padding: 10px 0; border-bottom: 1px solid rgba(107, 138, 130, 0.14);
}
.ad-hard-row:last-child { border-bottom: none; }
.ad-hard-main { min-width: 0; }
.ad-hard-title { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.ad-draft-row {
  display: flex; gap: 12px; align-items: flex-start; justify-content: space-between;
  padding: 10px 0; border-bottom: 1px solid rgba(107, 138, 130, 0.14);
}
.ad-draft-row:last-child { border-bottom: none; }
.ad-draft-main { min-width: 0; }
.ad-draft-title { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.ad-draft-meta { font-size: 12px; color: #6B7280; margin-top: 4px; }
.ad-draft-stem { font-size: 13px; color: #6B7280; margin: 6px 0 0; line-height: 1.5; }
.ad-input-points { width: 78px; }
/* 拖拽排序 */
.ad-drag-row { cursor: grab; }
.ad-drag-row.dragging, .ad-item-card.dragging { opacity: 0.45; }
.ad-td-grab { text-align: center; color: #6B8A82; user-select: none; cursor: grab; }
.ad-item-grab { align-self: center; padding: 0 6px; color: #6B8A82; user-select: none; cursor: grab; }
.ad-item-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 9px 12px;
  border-radius: 8px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.2));
  background: rgba(255, 255, 255, 0.72);
}
.ad-item-card.active { border-color: var(--meta-cyan, #111827); background: rgba(16, 185, 129, 0.08); }
.ad-item-main { flex: 1; min-width: 0; }
.ad-item-title { font-size: 13px; margin-bottom: 4px; }
.ad-item-meta { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.ad-item-id { font-size: 12px; color: var(--meta-text-dim, #6B7280); opacity: 0.7; }
.ad-item-tools { display: flex; gap: 6px; flex: none; }

.ad-type-group { margin-bottom: 12px; }
.ad-type-group-title { font-size: 12px; color: var(--meta-text-dim, #6B7280); margin-bottom: 6px; }
.ad-type-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px; }
.ad-type-btn {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  border-radius: 8px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.72);
  color: var(--meta-text, #111827);
  cursor: pointer;
  text-align: left;
  font-family: inherit;
}
.ad-type-btn:hover { border-color: var(--meta-cyan, #111827); background: rgba(16, 185, 129, 0.1); }
.ad-type-icon { font-size: 16px; }
.ad-type-label { font-size: 13px; font-weight: 600; }
.ad-type-desc { font-size: 12px; color: var(--meta-text-dim, #6B7280); opacity: 0.8; line-height: 1.4; }

.ad-editor { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); gap: 14px; margin-bottom: 14px; }
.ad-editor-form, .ad-editor-preview { margin-bottom: 0; }
.ad-verdict { margin-top: 10px; padding: 10px 12px; border-radius: 8px; border: 1px solid currentColor; font-size: 12px; }
.ad-verdict.ok { color: #6B7280; }
.ad-verdict.bad { color: #B91C1C; }
.ad-verdict-head { font-weight: 700; margin-bottom: 4px; }
.ad-verdict-line { color: var(--meta-text-dim, #6B7280); }

/* ================= 能力维度 ================= */
.ad-grid-dims { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.ad-dim-cell {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 8px;
  border-radius: 6px;
  border: 1px dashed var(--meta-border, rgba(16, 185, 129, 0.22));
}
.ad-dim-name { font-size: 12px; color: var(--meta-text-dim, #6B7280); }

/* ================= 5C ================= */
.ad-cat-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.ad-cat-tab {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 999px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.72);
  color: var(--meta-text, #111827);
  font-size: 13px;
  cursor: pointer;
}
.ad-cat-tab.active { border-color: var(--meta-cyan, #111827); background: rgba(16, 185, 129, 0.14); }
.ad-cat-count {
  font-size: 12px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(16, 185, 129, 0.22);
}
.ad-outcome-title { flex: 1; min-width: 220px; }
.ad-outcome-title .ad-input { font-size: 14px; font-weight: 600; }
.ad-conf {
  font-size: 12px;
  padding: 2px 9px;
  border-radius: 999px;
  border: 1px solid currentColor;
  white-space: nowrap;
}
.conf-high { color: #6B7280; }
.conf-medium { color: var(--meta-gold, #6B7280); }
.conf-low { color: #B91C1C; }

.ad-prov { display: flex; flex-direction: column; gap: 5px; }
.ad-prov-urls { display: flex; flex-direction: column; gap: 3px; }
.ad-link-out {
  font-size: 12px;
  color: var(--meta-cyan, #111827);
  word-break: break-all;
  text-decoration: none;
}
.ad-link-out:hover { text-decoration: underline; }
.ad-prov-evidence { font-size: 12px; color: var(--meta-text-dim, #6B7280); line-height: 1.6; }
.ad-prov-date { font-size: 12px; color: var(--meta-text-dim, #6B7280); opacity: 0.7; }
.ad-warn { font-size: 12px; color: var(--meta-gold, #6B7280); line-height: 1.7; }

.ad-bar { height: 6px; border-radius: 3px; background: rgba(16, 185, 129, 0.12); overflow: hidden; margin-bottom: 3px; }
.ad-bar-fill { height: 100%; background: linear-gradient(90deg, #111827, #111827); }

.ad-check { display: flex; align-items: center; gap: 7px; font-size: 13px; cursor: pointer; }
.ad-check input { accent-color: var(--meta-cyan, #111827); }

/* ================= 弹窗 ================= */
.ad-mask {
  position: fixed;
  inset: 0;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(3px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 60;
  padding: 24px;
}
.ad-modal {
  width: min(920px, 100%);
  max-height: 86vh;
  display: flex;
  flex-direction: column;
  border-radius: 12px;
  border: 1px solid var(--meta-cyan, #111827);
  background: #FFFFFF;
  box-shadow: 0 20px 60px rgba(16, 60, 45, 0.15);
}
.ad-modal-wide { width: min(1120px, 100%); }
.ad-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
}
.ad-modal-body { padding: 14px 16px; overflow-y: auto; flex: 1; }
.ad-modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
}

/* 出题抽屉底部：先讲清楚「发布」和「存草稿」的区别，再给按钮 */
.ad-gen-foot {
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
  background: rgba(14, 116, 144, 0.04);
}
.ad-gen-foot-hint {
  font-size: 12px;
  color: var(--meta-text-dim, #5B7183);
  line-height: 1.6;
}
.ad-gen-foot-hint b { color: var(--meta-cyan, #0e7490); }
.ad-gen-foot-btns {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}
.ad-proposal { margin-bottom: 10px; }

/* ================= toast ================= */
.ad-toast {
  position: fixed;
  top: 18px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 90;
  padding: 9px 20px;
  border-radius: 999px;
  font-size: 13px;
  border: 1px solid currentColor;
  background: rgba(255, 255, 255, 0.72);
  animation: ad-toast-in 0.18s ease-out;
}
.ad-toast.ok { color: #6B7280; }
.ad-toast.err { color: #B91C1C; }
@keyframes ad-toast-in {
  from { opacity: 0; transform: translate(-50%, -8px); }
  to { opacity: 1; transform: translate(-50%, 0); }
}

/* ================= 窄屏 ================= */
@media (max-width: 1080px) {
  .ad-grid2 { grid-template-columns: minmax(0, 1fr); }
  .ad-editor { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 780px) {
  .admin-view { flex-direction: column; height: auto; min-height: 100vh; }
  .ad-side { width: 100%; border-right: none; border-bottom: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25)); }
  .ad-nav { flex-direction: row; flex-wrap: wrap; }
  .ad-main { padding: 14px; }
}
/* ============================================================
   v2 视觉打磨层（2026-10）
   原则：不动结构与数据流，只把"能用"升级成"好看、有层次"：
   - 侧栏做玻璃质感 + 当前项左侧发光条
   - 卡片统一 16px 圆角、内高光、深阴影；标题区带渐变分隔
   - 题型画廊做成卡片墙（悬停抬起 + 图标砖）
   - 主按钮渐变 + 悬停微升起；危险操作只描边
   - 新增：三步引导条 / AI 建议卡 / 空态占位
   ============================================================ */
.admin-view {
  --ad-cyan: var(--meta-cyan, #111827);
  --ad-gold: var(--meta-gold, #6B7280);
  --ad-green: #6B7280;
  --ad-line: var(--meta-border, rgba(16, 185, 129, 0.2));
  --ad-text: var(--meta-text, #111827);
  --ad-dim: var(--meta-text-dim, #6B7280);
  --ad-card: linear-gradient(180deg, rgba(255, 255, 255, 0.72), rgba(255, 255, 255, 0.72));
  --ad-shadow: 0 2px 8px rgba(16, 60, 45, 0.06);
  background:
    radial-gradient(900px 460px at 88% -10%, rgba(20, 184, 166, 0.12), transparent 62%),
    radial-gradient(900px 480px at 6% 0%, rgba(16, 185, 129, 0.1), transparent 60%),
    linear-gradient(180deg, #FFFFFF 0%, #FFFFFF 100%);
}
.ad-side {
  width: 244px;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(12px);
  border-right: 1px solid var(--ad-line);
}
.ad-brand-icon {
  width: 40px; height: 40px; display: grid; place-items: center; font-size: 20px;
  border-radius: 13px;
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.22), rgba(20, 184, 166, 0.2));
  border: 1px solid rgba(16, 185, 129, 0.35);
  box-shadow: 0 0 22px rgba(16, 185, 129, 0.16);
}
.ad-brand-title { font-size: 16px; font-weight: 750; }
.ad-nav { gap: 6px; }
.ad-nav-item {
  position: relative; padding: 10px 12px 10px 14px; border-radius: 11px;
  border: 1px solid transparent; background: rgba(255, 255, 255, 0.72);
  font-size: 13px; transition: all 0.18s ease;
}
.ad-nav-item::before {
  content: ''; position: absolute; left: 5px; top: 22%; width: 3px; height: 56%;
  border-radius: 3px; background: transparent; transition: background 0.18s ease;
}
.ad-nav-item:hover { background: rgba(16, 185, 129, 0.09); border-color: rgba(16, 185, 129, 0.3); transform: translateX(2px); }
.ad-nav-item.active {
  background: linear-gradient(90deg, rgba(16, 185, 129, 0.22), rgba(16, 185, 129, 0.04));
  border-color: rgba(16, 185, 129, 0.5); box-shadow: 0 0 22px rgba(16, 185, 129, 0.16);
}
.ad-nav-item.active::before { background: var(--ad-cyan); box-shadow: 0 0 10px rgba(16, 185, 129, 0.7); }
.ad-btn, .ad-btn-ghost, .ad-btn-sm { transition: all 0.18s ease; }
.ad-btn {
  border: 1px solid rgba(16, 185, 129, 0.5);
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.92), rgba(20, 184, 166, 0.86));
  color: #0B3B2E; font-weight: 700; border-radius: 10px;
  box-shadow: 0 8px 20px rgba(16, 185, 129, 0.2);
}
.ad-btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 12px 26px rgba(16, 185, 129, 0.3); }
.ad-btn-ghost {
  border-radius: 10px; border: 1px solid var(--ad-line);
  background: rgba(16, 185, 129, 0.06);
}
.ad-btn-ghost:hover:not(:disabled) { background: rgba(16, 185, 129, 0.14); border-color: rgba(16, 185, 129, 0.45); }
.ad-btn-sm { border-radius: 9px; }
.ad-btn-sm.ad-danger { border-color: rgba(248, 113, 113, 0.4); color: #B91C1C; background: rgba(248, 113, 113, 0.08); }
.ad-card {
  border-radius: 16px; border: 1px solid var(--ad-line); background: var(--ad-card);
  box-shadow: var(--ad-shadow); padding: 16px 18px;
}
.ad-card-head { align-items: flex-start; gap: 14px; border-bottom: 1px dashed rgba(16, 185, 129, 0.14); padding-bottom: 10px; }
.ad-input, .ad-select { border-radius: 10px; background: rgba(255, 255, 255, 0.72); padding: 8px 11px; }
.ad-input:focus, .ad-select:focus { box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.14); }
.ad-chip {
  border-radius: 999px; border: 1px solid var(--ad-line);
  background: rgba(16, 185, 129, 0.08); color: var(--ad-cyan); padding: 2px 10px;
}
.ad-stage-tabs { gap: 8px; }
.ad-stage-tab { border-radius: 999px; transition: all 0.18s ease; }
.ad-stage-tab.active { box-shadow: 0 0 18px rgba(16, 185, 129, 0.18); }
.ad-item-card { border-radius: 14px; transition: all 0.18s ease; }
.ad-item-card:hover { border-color: rgba(16, 185, 129, 0.4); transform: translateY(-2px); box-shadow: 0 10px 24px rgba(16, 60, 45, 0.1); }

/* 题型画廊：卡片墙 */
.ad-gallery .ad-type-group-title {
  font-size: 12px; letter-spacing: 0.6px; color: var(--ad-dim);
  margin: 14px 0 8px; display: flex; align-items: center; gap: 8px;
}
.ad-gallery .ad-type-group-title::after {
  content: ''; flex: 1; height: 1px;
  background: linear-gradient(90deg, rgba(16, 185, 129, 0.28), transparent);
}
.ad-type-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px; }
.ad-type-btn {
  display: grid; grid-template-columns: 38px 1fr; grid-template-rows: auto auto;
  gap: 2px 10px; align-items: center; text-align: left;
  padding: 12px; border-radius: 14px;
  border: 1px solid var(--ad-line); background: rgba(255, 255, 255, 0.72);
  color: var(--ad-text); cursor: pointer; transition: all 0.18s ease;
}
.ad-type-btn:hover {
  border-color: rgba(16, 185, 129, 0.5); background: rgba(16, 185, 129, 0.1);
  transform: translateY(-2px); box-shadow: 0 12px 26px rgba(16, 185, 129, 0.14);
}
.ad-type-icon {
  grid-row: 1 / span 2; width: 38px; height: 38px; display: grid; place-items: center;
  font-size: 18px; border-radius: 11px; border: 1px solid rgba(16, 185, 129, 0.28);
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.16), rgba(20, 184, 166, 0.12));
}
.ad-type-label { font-size: 13px; font-weight: 700; }
.ad-type-desc {
  font-size: 12px; color: var(--ad-dim); line-height: 1.5;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

/* 三步引导条 */
.ad-steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 14px 0 18px; }
.ad-step {
  display: flex; align-items: center; gap: 11px; padding: 11px 13px; border-radius: 14px;
  border: 1px dashed var(--ad-line); background: rgba(255, 255, 255, 0.72);
  transition: all 0.18s ease;
}
.ad-step.on {
  border-style: solid; border-color: rgba(16, 185, 129, 0.45);
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.14), rgba(16, 185, 129, 0.02));
  box-shadow: 0 0 20px rgba(16, 185, 129, 0.12);
}
.ad-step-n {
  flex: 0 0 auto; width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
  font-size: 12px; font-weight: 800; color: var(--ad-cyan);
  border: 1px solid rgba(16, 185, 129, 0.4); background: rgba(16, 185, 129, 0.1);
}
.ad-step.on .ad-step-n { background: linear-gradient(135deg, var(--ad-cyan), #6B7280); color: #0B3B2E; border-color: transparent; }
.ad-step b { display: block; font-size: 13px; }
.ad-step i { font-style: normal; font-size: 12px; color: var(--ad-dim); }

/* AI 建议卡 */
.ad-ai { border-color: rgba(20, 184, 166, 0.35); background: linear-gradient(180deg, rgba(237, 233, 254, 0.7), rgba(255, 255, 255, 0.72)); }
.ad-ai-hint { margin: 6px 0 0; }
.ad-ai .ad-card-head { border-bottom-color: rgba(20, 184, 166, 0.22); }
.ad-empty {
  display: flex; align-items: center; gap: 12px; padding: 16px 18px; border-radius: 14px;
  border: 1px dashed var(--ad-line); background: rgba(255, 255, 255, 0.72); color: var(--ad-dim);
}
.ad-empty-icon { font-size: 24px; }
.ad-empty p { margin: 0; font-size: 13px; line-height: 1.75; }
.ad-empty b { color: var(--ad-cyan); }
.ad-modal { border-radius: 18px; border: 1px solid var(--ad-line); box-shadow: 0 30px 80px rgba(16, 60, 45, 0.18); }
.ad-modal-body { max-height: 62vh; }
.ad-proposal { border-radius: 14px; }
.ad-toast { border-radius: 12px; box-shadow: 0 14px 30px rgba(16, 60, 45, 0.14); }
.ad-state { border-radius: 16px; }

/* 无权限 / 加载失败：做成居中卡片，别让提示孤零零浮在空白里 */
.ad-state-error {
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: calc(100vh - 120px);
}
.ad-state-card {
  width: min(540px, 100%);
  padding: 34px 36px 30px;
  border-radius: 18px;
  background: #fff;
  border: 1px solid var(--ad-line, rgba(16, 185, 129, 0.22));
  box-shadow: 0 18px 44px rgba(16, 60, 45, 0.1);
  text-align: center;
}
.ad-state-icon { font-size: 34px; line-height: 1; }
.ad-state-title { margin: 12px 0 8px; font-size: 18px; font-weight: 750; color: var(--meta-text, #111827); }
.ad-state-error .ad-state-msg { margin: 0; font-size: 13px; color: #6b7280; }
.ad-state-error .ad-state-hint { margin: 10px auto 0; }
.ad-state-error .ad-state-actions { justify-content: center; }

/* 侧栏在无权限时整体置灰，避免"点了没反应" */
.ad-nav-item:disabled { opacity: 0.45; cursor: not-allowed; }
.ad-nav-item:disabled:hover { border-color: var(--ad-line, rgba(16, 185, 129, 0.2)); }
.ad-save-all {
  width: 100%;
  margin-top: 8px;
  font-size: 12px;
}
.ad-new-course-btn { margin-top: 8px; width: 100%; font-size: 13px; }
.ad-create-field { margin-bottom: 16px; display: flex; flex-direction: column; gap: 6px; }
.ad-create-field .ad-label { font-size: 13px; color: var(--ad-dim); }
.ad-radio-group { display: flex; flex-direction: column; gap: 8px; }
.ad-radio { display: flex; align-items: center; gap: 6px; font-size: 13px; cursor: pointer; }
.ad-radio input { accent-color: var(--ad-cyan, #111827); }
.ad-create-error { color: #DC2626; font-size: 13px; margin: 4px 0 0; }
.ad-textbook-error { color: #DC2626; font-size: 13px; margin: 8px 0 0; }
.ad-textbook-preview { margin-top: 14px; }

.ad-textbook-preview summary { cursor: pointer; padding: 8px 0; }
.ad-textbook-list { list-style: none; margin: 10px 0 0; padding: 0; max-height: 300px; overflow-y: auto; display: grid; gap: 6px; }
.ad-textbook-list li { font-size: 13px; padding: 6px 10px; border-radius: 8px; border: 1px solid var(--ad-line); background: rgba(255,255,255,0.72); }
.ad-textbook-list li i { display: block; font-style: normal; color: var(--ad-dim); font-size: 12px; margin-top: 2px; }
.ad-state-hint {
  max-width: 74ch; margin: 10px 0 0; font-size: 13px; line-height: 1.8; color: var(--ad-dim);
}
.ad-state-hint a { color: var(--ad-cyan); }
.ad-state-hint code { color: var(--ad-gold); font-size: 12px; }
.ad-state-actions { display: flex; align-items: center; gap: 10px; margin-top: 14px; }

/* AI 建议做成右侧抽屉：老师能一边看自己写的题，一边看智能体给的候选 */
.ad-mask-drawer { align-items: stretch; justify-content: flex-end; padding: 0; }
.ad-modal.ad-drawer {
  width: min(780px, 66vw); height: 100%; max-height: none;
  border-radius: 18px 0 0 18px; border-right: none;
  animation: ad-drawer-in 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}
.ad-drawer .ad-modal-body { max-height: none; padding: 16px 18px; }
.ad-drawer-hint { margin: 6px 0 0; }
@keyframes ad-drawer-in {
  from { transform: translateX(48px); opacity: 0.5; }
  to { transform: none; opacity: 1; }
}
@media (max-width: 900px) {
  .ad-modal.ad-drawer { width: 100%; border-radius: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .ad-modal.ad-drawer { animation: none; }
}
@media (prefers-reduced-motion: reduce) {
  .ad-nav-item, .ad-type-btn, .ad-btn, .ad-item-card, .ad-step { transition: none; }
  .ad-type-btn:hover, .ad-btn:hover:not(:disabled), .ad-item-card:hover { transform: none; }
}

</style>
