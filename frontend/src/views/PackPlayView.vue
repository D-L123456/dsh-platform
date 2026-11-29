<template>
  <div class="pack-play theme-book">
    <!-- 背景光效（纯装饰） -->
    <div class="pp-aurora" aria-hidden="true"><span /><span /><span /></div>

    <!-- 全息顶栏：对标 open2_3d/ChallengeView.vue 的 .holo-topbar。
         标题由课程包 course.name 驱动，不写死任何一门课。 -->
    <header v-if="manifest" class="holo-bar">
      <span class="holo-bar-title">{{ holoTitle }}</span>
      <div class="holo-bar-actions">
        <button class="holo-bar-back" type="button" @click="goBack">← 返回主页</button>
        <button class="holo-bar-kg" type="button" @click="goKnowledgeGraph">知识图谱</button>
      </div>
    </header>

    <div v-if="forbidden" class="pp-error">
      <span>你还没有加入《{{ course?.name || currentCourseId }}》，加入后才能闯关。</span>
      <button class="pp-btn" @click="router.push('/courses')">去选课中心</button>
    </div>
    <div v-else-if="error" class="pp-error">
      <span v-if="courseMissing">
        这门课已不存在（可能被删除或改名），已清除打开记录。
      </span>
      <span v-else>学科包加载失败：{{ error }}</span>
      <button v-if="courseMissing" class="pp-btn" @click="router.push('/courses')">去选课中心</button>
      <button v-else class="pp-btn" @click="reload">重试</button>
    </div>

    <div v-else-if="loading && !manifest" class="pp-loading">正在加载学科包…</div>

    <div v-else-if="manifest" class="pp-body">
      <!-- ============ 左：本关导航（只讲"当前这一关"，整页锁一屏） ============ -->
      <aside class="pp-side">
        <!-- 唯一的全局出口：顶栏 HUD 已下线，这里保留一个返回，避免学生被困在本页 -->
        <button
          class="pp-back"
          type="button"
          :title="isTeacher ? '返回建课工作台' : '返回我的能力'"
          @click="goBack"
        >
          <span class="pp-back-arrow">←</span>{{ isTeacher ? '工作台' : '我的能力' }}
        </button>

        <!-- 关卡介绍 / AI助学：对齐参考站 challenge 页的信息架构 -->
        <div class="pp-tabs">
          <button class="pp-tab" type="button" :class="{ on: sideTab === 'intro' }" @click="sideTab = 'intro'">关卡介绍</button>
          <button class="pp-tab" type="button" :class="{ on: sideTab === 'ai' }" @click="sideTab = 'ai'">AI助学</button>
        </div>


        <div v-show="sideTab === 'intro'" class="pp-intro">

        <div v-if="lockHint" class="pp-lockhint">{{ lockHint }}</div>

        <!-- 锁定关卡不渲染（level_locks 缺失视为全解锁，按现状渲染）。
             仅剩一个可见关卡时隐藏 chip 行：信息与下方关卡标题完全重复 -->
        <div v-if="visibleLevels.length > 1" class="pp-levels">
          <button
            v-for="lv in visibleLevels"
            :key="'sel' + lv.lv"
            class="pp-level-chip"
            :class="{ on: lv.lv === activeLevelNo, all: levelPassed(lv), failed: levelFailed(lv), locked: isLevelLocked(lv.lv) }"
            :title="isLevelLocked(lv.lv) ? lockReasonOfLevel(lv) : 'L' + lv.lv + ' ' + lv.title"
            @click="isLevelLocked(lv.lv) ? flashLock(lockReasonOfLevel(lv)) : selectLevel(lv)"
          >
            <b>{{ isLevelLocked(lv.lv) ? '🔒' : 'L' + lv.lv }}</b>
            <span v-if="levelFailed(lv)">未通过{{ failedScoreText(lv) }}</span>
            <span v-else>{{ doneInLevel(lv) }}/{{ (lv.tasks || []).length }}</span>
          </button>
        </div>

          <template v-if="activeLevel">
            <h3 class="pp-level-title">
              {{ activeLevel.title }}
              <span v-if="activeLevel.stars" class="pp-level-stars">{{ '★'.repeat(activeLevel.stars) }}</span>

            </h3>

            <div class="pp-block">
              <div class="pp-block-label">综合目标</div>
              <p class="pp-block-text">{{ activeLevel.goal || '学科包未写这一关的目标。' }}</p>
            </div>

            <div class="pp-block">
            <div class="pp-block-label">本关卡包含<i>{{ (activeLevel.tasks || []).length }} 个任务</i></div>
            <ol class="pp-path">
              <li
                v-for="t in activeLevel.tasks"
                :key="t.id"
                class="pp-path-item"
                :data-state="nodeState(t.id)"
                :data-blocked="nodeBlocked(t.id) ? '1' : undefined"
              >
                <button
                  class="pp-task"
                  :class="{ active: t.id === activeTaskId, done: completedTasks.includes(t.id), locked: isTaskLocked(t.id) }"
                  :title="isTaskLocked(t.id) ? lockReasonOfLevel(activeLevel) : (recommendationReasonOfTask(t.id) || nodeBlockedHint(t.id))"
                  @click="selectTask(t.id)"
                >
                  <span class="pp-task-id">{{ t.id }}</span>
                  <span class="pp-task-name">{{ t.name }}</span>
                  <span
                    class="pp-task-mark"
                    :data-state="nodeState(t.id)"
                    :data-blocked="nodeBlocked(t.id) ? '1' : undefined"
                  >{{ isTaskLocked(t.id) ? '🔒' : nodeMark(t.id) }}</span>
                </button>
              </li>
            </ol>
          </div>

          <!-- 与参考站「本关卡能提升的赛证研岗匹配度」一一对应：
               由学科包的 outcomes.requirements × task_ability 算出来，非学科写死 -->
          <div v-if="holoMatchCats.length && !policyClosed" class="pp-block">
            <div class="pp-block-label">本关卡能提升的赛证研岗匹配度</div>
            <div class="pp-match-grid">
              <div
                v-for="(c, ci) in holoMatchCats"
                :key="c.id"
                class="pp-match-card fx-fade"
                :style="{ '--m': c.color, '--fx-i': ci }"
              >
                <div class="pp-match-bar-top"></div>
                <div class="pp-match-head">
                  <span class="pp-match-emoji">{{ c.emoji }}</span> {{ c.label }}
                </div>
                <div v-for="o in c.items" :key="o.id" class="pp-match-item" :title="o.title">
                  <div class="pp-match-row"><span>{{ o.title }}</span><b><FxNumber :value="Number(o.match)" suffix="%" /></b></div>
                  <div class="pp-match-bar"><i class="fx-bar" :style="{ width: o.match + '%' }"></i></div>
                </div>
              </div>
            </div>
          </div>

          <!-- AI 闯关报告：本关每个子任务一行，全部完成后再出一条关卡总结 -->
          <div v-if="activeLevel && !policyClosed" class="pp-report-block">
            <div class="pp-report-head">AI 闯关报告</div>
            <button
              v-for="(t, ri) in activeLevel.tasks || []"
              :key="'rep' + t.id"
              class="pp-report-row fx-fade"
              :class="{ ok: completedTasks.includes(t.id) }"
              :style="{ '--fx-i': ri }"
              type="button"
              :disabled="!completedTasks.includes(t.id)"
              @click="openTaskReport(t.id)"
            >
              <span class="pp-rr-id">{{ t.id }}</span>
              <span class="pp-rr-name">{{ t.name }}</span>
              <span class="pp-rr-tag">AI报告</span>
              <span class="pp-rr-mark">{{ completedTasks.includes(t.id) ? '✓' : '—' }}</span>
            </button>
            <button
              class="pp-report-row pp-rr-level"
              :class="{ ok: levelAllDone }"
              type="button"
              :disabled="!levelAllDone"
              @click="openLevelReport"
            >
              <span class="pp-rr-name">关卡总结报告</span>
              <span class="pp-rr-mark">{{ levelAllDone ? '✓' : '—' }}</span>
            </button>
          </div>
          </template>
        </div>

        <!-- 闯关页左栏不出现任何班级信息（班级码 / 成员数 / 建班 / 入班）：
             那些都在「我的班级」(/classes) 与「选课中心 → 班级学习」里，这里只讲这一关怎么过。 -->

        <div v-show="sideTab === 'ai'" class="pp-ai">
          <AIAssistantPanel
            v-if="activeTaskId"
            :task-id="activeTaskId"
            :course-id="currentCourseId"
            :stage="activeStage"
          />
          <p v-else class="pp-ai-empty">先从左侧选一个任务，AI 才能给这一步的提示。</p>
        </div>
      </aside>

      <!-- ============ 右：作答区 ============ -->
      <main class="pp-main">
        <!-- 本班本轮未开放 / 已截止：整块作答区只说明状态，不给任何可答入口 -->
        <div v-if="policyClosed" class="pp-empty pp-glass pp-closed">
          <div class="pp-empty-icon">🔒</div>
          <p><b>{{ closedText }}</b></p>
          <p class="pp-empty-hint">{{ policy?.class_name }} · 到时间后自动开放，无需刷新重试。</p>
        </div>
        <div v-else-if="!activeTaskId" class="pp-empty pp-glass">
          <div class="pp-empty-icon">👈</div>
          <p>从左侧路径上选一个任务开始闯关</p>
          <!-- 空状态正好用来解释"为什么推荐这一个"（图谱驱动，不是按顺序硬排） -->
          <p v-if="recommendation.id" class="pp-empty-rec">
            🎯 建议从
            <b>{{ recommendation.id }}《{{ levels.flatMap((lv: any) => lv.tasks ?? []).find((t: any) => t.id === recommendation.id)?.name || recommendation.id }}》</b>
            开始：{{ recommendation.reason }}
          </p>
          <button v-if="recommendation.id" class="pp-empty-go" @click="selectTask(recommendation.id)">
            开始这一关 →
          </button>
          <p class="pp-empty-hint">
            本页所有内容（关卡、题目、题型）都来自学科包
            <code>packs/{{ currentCourseId }}.yaml</code>，切换学科包即可整站换课。
          </p>
        </div>

        <template v-else>

          <section class="pp-task-head pp-glass">
            <div class="pp-task-titlewrap">
              <div class="pp-task-topline">
                <span class="pp-task-id">{{ activeTaskId }}</span>

                <span
                  v-if="currentLevel"
                  class="pp-task-level"
                  :class="{ 'pp-editable': isTeacher }"
                  :title="isTeacher ? '点击修改关卡名称' : ''"
                  @click="editLevelTitle"
                >
                  L{{ currentLevel.lv }} · {{ currentLevel.title }}
                </span>
              </div>
              <!-- 老师点一下就能改任务名/描述，学生看到的仍是纯文本 -->
              <input
                v-if="editField === 'name'"
                v-model="editValue"
                class="pp-edit-input pp-edit-title"
                maxlength="24"
                @blur="commitTaskEdit"
                @keyup.enter="commitTaskEdit"
                @keydown.esc="editField = ''"
              />
              <h2
                v-else
                class="pp-task-title"
                :class="{ 'pp-editable': isTeacher }"
                :title="isTeacher ? '点击修改任务名' : ''"
                @click="startEditTask('name', currentTask?.name || '')"
              >{{ currentTask?.name }}</h2>

              <textarea
                v-if="editField === 'desc'"
                v-model="editValue"
                class="pp-edit-input pp-edit-desc"
                rows="2"
                @blur="commitTaskEdit"
                @keydown.esc="editField = ''"
              />
              <p
                v-else-if="currentTask?.description || isTeacher"
                class="pp-task-desc"
                :class="{ 'pp-editable': isTeacher }"
                :title="isTeacher ? '点击修改说明' : ''"
                @click="startEditTask('desc', currentTask?.description || '')"
              >{{ currentTask?.description || '点击添加任务说明' }}</p>


            </div>

            <div class="pp-task-meta">
              <span v-if="taskState" class="pp-badge" :class="taskState.completed ? 'ok' : 'warn'">
                <template v-if="taskState.completed">已通关 · <FxNumber :value="Number(taskState.score)" /> 分</template><template v-else>未通关</template>
              </span>
              <span
                v-if="rewardText"
                class="pp-task-reward"
                :class="{ 'pp-editable': isTeacher }"
                :title="isTeacher ? '点击修改积分' : ''"
                @click="editReward"
              >{{ rewardText }}</span>
              <!-- 知识图谱入口：跳到本任务涉及的知识点在图谱中的位置 -->
              <button
                v-if="taskKnowledgeCount"
                class="pp-kg-btn"
                type="button"
                :title="'查看「' + (currentTask?.name || '') + '」涉及的知识点图谱'"
                @click="goKnowledgeGraph"
              >
                🕸 知识图谱<em>{{ taskKnowledgeCount }}</em>
              </button>
            </div>
          </section>

          <!-- 阶段 stepper -->
          <nav class="pp-stages holo-stages">
            <button
              v-for="(s, i) in holoStages"
              :key="s.stage"
              class="pp-stage-tab"
              :class="{ active: s.stage === activeStage, done: (stageScores[s.stage] ?? 0) > 0, placeholder: s.placeholder }"
              :disabled="s.placeholder"
              @click="goStage(s.stage)"
            >
              <span class="holo-stage-dot" :class="'d' + i"></span>
              <span class="pp-stage-name">{{ s.label }}</span>
              <span class="holo-stage-star">★</span>
            </button>
          </nav>

          <!-- 业务场景：来自任务描述（database.yaml 的 1.1 就自带【业务场景】），放在阶段 tabs 下面、题目区上面 -->
          <div class="holo-scene">
            <span class="holo-scene-tag">业务场景</span>
            <span class="holo-scene-text">{{ holoScene }}</span>
          </div>

          <!-- 题目头：阶段标题 + 说明都来自学科包 stages[taskId][stage] -->
          <div class="holo-stage-head">
            <div class="holo-stage-head-main">
              <h3 class="holo-stage-title">{{ holoStageTitle }}</h3>
              <p class="holo-stage-desc">{{ holoStageDesc }}</p>
            </div>
          </div>

          <!-- 题目：整段连续作答，不再按组分页（翻组会把同一阶段割成几屏） -->
          <div class="holo-arena q-holo">
            <div class="holo-arena-top">
              <span class="holo-arena-tag">STAGE {{ activeStage + 1 }}</span>
              <span class="holo-arena-count">{{ currentItems.length }} 道题目</span>
              <span class="holo-arena-line"></span>
              <span class="holo-arena-status">{{ stageAnsweredCount }}/{{ currentItems.length }} 已作答</span>
            </div>

            <div v-if="currentItems.length" class="pp-items">
              <div
                v-for="(it, qIdx) in currentItems"
                :key="it.id"
                :id="'q-' + it.id"
                class="holo-q"
              >
                <!-- 题号：一个阶段连着做多道题时，学生要能说清"我在做第几题"。
                     黄铜只做序号/名次，符合视觉规范；分隔线让题与题有边界。 -->
                <div class="holo-q-head">
                  <span class="holo-q-no">第 {{ qIdx + 1 }} 题</span>
                  <span class="holo-q-total">/ 共 {{ currentItems.length }} 题</span>
                  <i class="holo-q-rule"></i>
                </div>
                <!-- 上次用变式答对了：原题恢复了，但要说清楚"这题已经通过"，
                     否则学生会以为没做过，手一抖再答一次把分数打下去 -->
                <div v-if="it.passed_by_variant" class="pp-passed-note">
                  <span class="pp-passed-tag">已通过</span>
                  <span class="pp-passed-txt">
                    {{ it.passed_note || '上次用同考点的变式题答对了，本题已通过' }}
                  </span>
                </div>
                <!-- 换题提示：这道原题上次做错了，本轮下发的是同考点的变式 -->
                <div v-if="it.retry_of" class="pp-retry-note">
                  <span class="pp-retry-tag">变式题</span>
                  <span class="pp-retry-txt">
                    {{ it.retry_reason || '上次这道题没做对，已换成同考点的变式题' }}
                  </span>
                </div>
                <StageRunner
                  :item="it"
                  :disabled="stageLocked"
                  :saved-answer="stageAnswers[it.id]"
                  :verdict="stageVerdicts[it.id] ?? null"
                  :redo-locked="redoLocked(it.id)"
                  @answer-change="onAnswerChange(it.id, $event)"
                >
                  <!-- 这一题当场答错：就地给"换个变式题重做"，紧贴解析下方。
                       题库没配备选时直说，不给点了没反应的死按钮。 -->
                  <template #after-verdict>
                    <div v-if="itemWrongHere(it)" class="holo-q-retry">
                      <button
                        v-if="(it as any).has_variant"
                        type="button"
                        class="holo-q-retry-go"
                        @click="retryOneItem(it.id, qIdx)"
                      >
                        换题重做
                      </button>
                      <span v-else class="holo-q-retry-none">
                        这道题题库里还没有备选题，先看解析；也可以点页面下方的「同类再练」
                      </span>
                    </div>
                  </template>
                </StageRunner>
              </div>
            </div>

            <!-- 阶段级唯一提交入口（R1）：全部作答后才可用，一次提交整阶段判分 -->
            <div v-if="currentItems.length" class="holo-submit" :class="{ err: !!submitError }">
              <span class="holo-submit-info">
                <template v-if="submitError">{{ submitError }}</template>
                <template v-else-if="stageLocked">本阶段已提交</template>
                <template v-else>已作答 <b>{{ stageAnsweredCount }}</b>/{{ currentItems.length }} 题</template>
              </span>
              <button
                class="holo-submit-btn"
                type="button"
                :disabled="!canSubmitStage"
                @click="submitCurrentStage"
              >
                {{ submittingStage ? '提交中…' : '提交本阶段' }}
              </button>
            </div>
            <!-- 空题库也要撑起题区：虚线空位 + 下一步引导，而不是一条白条 + 大片空白 -->
            <div v-else class="holo-arena-empty">
              <div class="holo-dashes"><span></span><span></span><span></span></div>
              <p>本阶段还没有配置题目</p>
              <small>可以切换到左侧其它任务，或由老师在「关卡任务」里为 {{ activeTaskId }} 添加题目。</small>
              <button v-if="isTeacher" class="holo-empty-go" type="button" @click="goBack">去关卡任务配置 →</button>
            </div>
          </div>


          <!-- 做错之后：换题入口已经挪到**每道错题下面**（holo-q-retry），
               这里只保留汇总说明 + 不计分的「同类再练」。
               全局"换个情境重做"按钮已删：它一次换整卷，且题库没备选时点了没反应。 -->
          <div v-if="wrongInfo.total && !doneTaskCompleted" class="pp-practice">
            <span class="pp-practice-txt">
              <template v-if="wrongInfo.retryable">
                这一组有 <b>{{ wrongInfo.retryable }}</b> 道没做对 —— 每题下方可以「换题重做」
              </template>
              <template v-else>
                这 <b>{{ wrongInfo.total }}</b> 道题还没有备选题 —— 先看解析，或做「同类再练」
              </template>
            </span>
            <button class="pp-practice-alt" type="button" @click="openPractice()">
              同类再练（不计分）
            </button>
          </div>

          <!-- 常驻「本阶段进度 / 进入下一阶段」条已移除：
               阶段切换用上方三档页签、关卡切换用左栏关卡卡，答完的推进交给完成弹窗
               （继续 / 下一关 / 闯关报告）。做题时底部不再压一条重复导航。 -->
        </template>
      </main>
    </div>

    <!-- 同类再练：做错之后换个情境再练一遍（只判分、不入账） -->
    <VariantPractice
      v-if="practiceOpen"
      :course-id="currentCourseId"
      :task-id="activeTaskId"
      :stage="activeStage"
      :item-id="practiceSource"
      @close="practiceOpen = false"
    />

    <!-- AI 闯关报告：客观指标（用时 / 错误次数 / 综合评分）+ 评语 + 进入下一关 -->
    <div v-if="reportOpen" class="pp-guide">
      <div class="pp-guide-mask" @click="reportOpen = false" />
      <section class="pp-guide-card pp-report-card">
        <h3 class="pp-guide-title">
          {{ reportKind === 'level'
            ? '🏅 本关综合报告 · ' + (activeLevel?.title || '')
            : '📊 闯关报告 · ' + (reportTaskName || currentTask?.name || activeTaskId) }}
        </h3>
        <p class="pp-report-meta">
          {{ course?.name }} · L{{ currentLevel?.lv }} {{ currentLevel?.title }}
          <template v-if="reportKind === 'task'"> · 已答 <FxNumber :value="Number(reportMeta?.answered ?? answeredIds.size)" />/<FxNumber :value="Number(reportMeta?.total ?? currentItems.length)" /> 题</template>
        </p>

        <div class="pp-metrics">
          <div class="pp-metric fx-fade" :style="{ '--fx-i': 0 }"><b>{{ durationText }}</b><span>本次用时</span></div>
          <div class="pp-metric fx-fade" :style="{ '--fx-i': 1 }"><b>{{ wrongText }}</b><span>错误次数</span></div>
          <div class="pp-metric hi fx-fade" :style="{ '--fx-i': 2 }"><b>{{ compositeText }}</b><span>综合评分</span></div>
        </div>

        <div v-if="reportBusy || levelBusy" class="pp-report-busy">AI 正在分析你的作答…</div>
        <pre v-else class="pp-report-body">{{ activeReportText || '还没有评语，点「重新生成」试试。' }}</pre>

        <div v-if="reportKind === 'level' && levelReport?.tasks?.length" class="pp-lt-list">
          <div class="pp-block-label">各子任务</div>
          <div v-for="(t, li) in levelReport.tasks" :key="t.task_id" class="pp-lt-row fx-fade" :style="{ '--fx-i': li }">
            <span class="pp-lt-name">{{ t.task_id }} {{ t.name }}</span>
            <span class="pp-lt-meta">{{ fmtDuration(t.duration_sec) }} · 错 {{ t.wrong_count }} 次</span>
            <b class="pp-lt-score">{{ t.done ? t.composite : '—' }}</b>
          </div>
        </div>

        <div class="pp-report-actions">
          <button class="pp-guide-go" type="button" :disabled="!nextLevelTaskId" @click="goNextLevel">
            {{ nextLevelTaskId ? '进入下一关 →' : '已是最后一关' }}
          </button>
          <button class="pp-guide-chip" type="button" :disabled="reportBusy || levelBusy" @click="regenCurrent">
            {{ reportBusy || levelBusy ? '生成中…' : '重新生成' }}
          </button>
          <button class="pp-guide-chip" type="button" @click="reportOpen = false">关闭</button>
        </div>
      </section>
    </div>

    <!-- 阶段完成弹窗：闯关报告的入口放在这里 —— 答完一题才有东西可报告 -->
    <div v-if="doneOpen" class="pp-guide">
      <div class="pp-guide-mask" @click="doneOpen = false" />
      <section class="pp-guide-card pp-done-card">
        <!-- 庆祝徽章 + 大号得分重心 + 指标小卡 + 主次分层的按钮；
             只动视觉，advanceFromDone / 闯关报告入口的行为不变。 -->
        <div class="pp-done-badge">
          <svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">
            <g class="pp-done-spark">
              <line x1="32" y1="2" x2="32" y2="7" />
              <line x1="2" y1="32" x2="7" y2="32" />
              <line x1="57" y1="32" x2="62" y2="32" />
              <line x1="9" y1="9" x2="13.5" y2="13.5" />
              <line x1="55" y1="9" x2="50.5" y2="13.5" />
            </g>
            <circle class="pp-done-ring" cx="32" cy="32" r="24" fill="none" stroke="currentColor" stroke-width="3" />
            <path class="pp-done-check" d="M21 33l7.5 7.6 15-15.6" fill="none" stroke="currentColor"
                  stroke-width="4" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </div>
        <div class="pp-done-head">
          <h3 class="pp-guide-title">{{ doneTaskCompleted ? '任务通关' : '本阶段完成' }}</h3>
          <p class="pp-done-sub">
            {{ activeTaskId }} {{ currentTask?.name }} · L{{ currentLevel?.lv }} {{ currentLevel?.title }}
          </p>
        </div>
        <div class="pp-done-score">
          <span class="pp-done-num"><FxNumber :value="Number(doneScore)" /></span>
          <span class="pp-done-unit">分</span>
          <span class="pp-done-label">本阶段</span>
        </div>
        <div class="pp-done-facts">
          <div class="pp-done-fact"><b>{{ stageDurationText }}</b><span>用时</span></div>
          <div class="pp-done-fact"><b>{{ doneCorrectText }}</b><span>答对</span></div>
          <div class="pp-done-fact"><b>{{ wrongItems.length }}</b><span>错误</span></div>
          <div v-if="doneTaskCompleted" class="pp-done-fact"><b>{{ Number(taskState?.score ?? doneScore) }}</b><span>任务总分</span></div>
        </div>
        <div class="pp-done-actions">
          <button class="pp-guide-go pp-done-primary" type="button" :disabled="!advanceAvailable" @click="advanceFromDone">
            {{ advanceLabel }}
          </button>
          <div class="pp-done-links">
            <!-- 闯关报告只在通关（最后一个保留阶段）时给入口，中途阶段不出现 -->
            <button v-if="nextStageNo === null" class="pp-guide-chip" type="button" @click="openReportFromDone">闯关报告</button>
            <!-- 重试本关只在"本阶段有错题且任务未通关"时出现：通关后不再提供重做 -->
            <button
              v-if="wrongItems.length && !doneTaskCompleted"
              class="pp-guide-chip"
              type="button"
              title="答错的题会换成同考点的变式题，不能再照抄上次的答案"
              @click="retryStage"
            >重试本关</button>
            <button class="pp-guide-chip" type="button" @click="doneOpen = false">留在此页</button>
          </div>
        </div>
      </section>
    </div>

    <!-- 关卡指引：对齐老版进入关卡时的引导卡（每关每门课只弹一次） -->
    <div v-if="guideOpen && activeLevel" class="pp-guide">
      <div class="pp-guide-mask" @click="guideOpen = false" />
      <section class="pp-guide-card">
        <div class="pp-guide-icon">📖</div>
        <h3 class="pp-guide-title">关卡指引 · {{ activeLevel.title }}</h3>
        <div class="pp-guide-block">
          <div class="pp-guide-label">综合目标</div>
          <p class="pp-guide-text">{{ activeLevel.goal || '——' }}</p>
        </div>
        <div class="pp-guide-block">
          <div class="pp-guide-label">本关卡包含任务</div>
          <div class="pp-guide-chips">
            <button
              v-for="t in activeLevel.tasks"
              :key="'g' + t.id"
              class="pp-guide-chip"
              type="button"
              @click="startFromGuide(t.id)"
            >{{ t.id }} {{ t.name }}</button>
          </div>
        </div>
        <div class="pp-guide-block">
          <div class="pp-guide-label">挑战说明</div>
          <p class="pp-guide-text">
            每个任务分几个阶段，按左侧「本关卡包含」的顺序推进；答完一题提交即判分，
            随时可以回看知识点与教材。
          </p>
        </div>
        <button class="pp-guide-go" type="button" @click="guideOpen = false">开始挑战</button>
      </section>
    </div>

    <!-- 通关彩带（纯 CSS，无依赖） -->
    <div v-if="celebrate" class="pp-confetti" aria-hidden="true">
      <span v-for="c in confetti" :key="c.i" :style="c.style" />
    </div>

  </div>
</template>

<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
/**
 * 学生端闯关页 —— 完全由学科包驱动，且刻意做成「游戏化路径」的样子。
 *
 * 这个组件里没有任何一处学科相关的判断：关卡、任务、题目、题型
 * 全部来自 GET /courses/{id}/manifest。切换学科包即可整站换课。
 *
 * 视觉约定：
 *  - 左侧是闯关路径（关卡 -> 任务节点，蛇形排布，已完成/推荐/未开始三态）
 *  - 右侧是作答区（任务卡 -> 阶段 stepper -> 题目 -> 结算）
 *  - 通关时撒一次彩带（纯 CSS 粒子，不引第三方库）
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Award, BookOpen, Briefcase, Circle, FlaskConical, Trophy } from 'lucide-vue-next'
import StageRunner from '@/components/challenge/StageRunner.vue'
import VariantPractice from '@/components/challenge/VariantPractice.vue'
import AIAssistantPanel from '@/components/challenge/AIAssistantPanel.vue'
import {
  getCourses,
  getProgress,
  getTaskState,
  submitStage,
  type QuestionItem,
  type StageSubmitResult,
  type Verdict,
} from '@/api/course'
import api from '@/api/http'
import { isAnswerEmpty } from '@/question-types/shared'
import { streamChatMessage, type ChatMessage } from '@/api/ai'
import { getTaskReport, generateTaskReport, getLevelReport, generateLevelReport } from '@/api/report'
import { saveLevels } from '@/api/admin'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { useGraphGuidance } from '@/composables/useGraphGuidance'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
/** 唯一的全局出口：老师回工作台，学生回"我的能力" */
function goBack() {
  const id = manifest.value?.course?.id ?? route.params.courseId ?? ''
  router.push(isTeacher.value ? `/studio/${id}` : `/capability/${id}`)
}

/** 跳「知识图谱」页：教材章节图（/graph/:cid/book），与老师第 1 步编辑的是同一张。
 *  带上当前任务 id，图谱会高亮本任务涉及的章节。
 *  注意：首页能力图谱的「完整图谱」走 /graph/:cid（能力图谱只读画布），两者不要混。 */
function goKnowledgeGraph() {
  const id = manifest.value?.course?.id ?? route.params.courseId ?? ''
  router.push({ path: '/graph/' + id + '/book', query: { task: activeTaskId.value || undefined } })
}
/** 当前任务覆盖的知识点数量（0 时隐藏图谱入口） */
const taskKnowledgeCount = computed(() => (currentTask.value?.knowledge_nodes ?? []).length)
const {
  manifest, loading, error, forbidden, courseMissing, currentCourseId, course, levels,
  load, switchCourse, refresh, stagesOf,
  refreshWithRetry,
} = useSubjectPack()

// ---- 身份（教师端可编辑关卡名/任务名，学生端只读） ----
const userStore = useUserStore()
const isTeacher = computed(() => userStore.role === 'teacher')

const courses = ref<any[]>([])
const activeTaskId = ref<string>('')
const activeStage = ref<number>(0)
const savedAnswers = ref<Record<string, any>>({})
const taskState = ref<any>(null)
const lastResult = ref<StageSubmitResult | null>(null)
const stageScores = ref<Record<number, number>>({})
/** 本阶段作答聚合（item_id -> 作答）：StageRunner 实时上报 + localStorage 草稿恢复 */
const stageAnswers = ref<Record<string, any>>({})
/** 本阶段提交后统一下发的判题结果（item_id -> verdict，渲染对错/解析） */
const stageVerdicts = ref<Record<string, Verdict>>({})
/** 本阶段已提交：全部题锁定（disabled），错题走「重试本关 / 换题重做」链路 */
const stageLocked = ref(false)
const submittingStage = ref(false)
const submitError = ref('')
const completedTasks = ref<string[]>([])
/** 通过（任务总分 ≥60）的任务：解锁与闯关页显示口径，与 completed_tasks（作答完成口径）分离 */
const passedTasks = ref<string[]>([])
/** /progress.stage_scores：task_id -> { "<stage_no>": score }（原始字符串键保留），阶段解锁判定用 */
const progressStageScores = ref<Record<string, Record<string, number>>>({})
/** /progress.task_scores：task_id -> 任务总分，关卡芯片「未通过 x/60」用 */
const taskScores = ref<Record<string, number>>({})
const rewardScore = ref<number | null>(null)

/** 及格线（与后端 learning.PASS_SCORE 一致）：前端只做显示层过滤，拦截由提交守卫负责 */
const PASS_SCORE = 60
/** 顺序解锁的班：后端算好「哪几关还锁着」，前端只负责显示 */
const levelLocks = ref<Record<string, boolean>>({})
/** 点被锁的内容时给一句人话，而不是毫无反应 */
const lockHint = ref('')
let lockHintTimer = 0
function flashLock(msg: string) {
  lockHint.value = msg
  window.clearTimeout(lockHintTimer)
  lockHintTimer = window.setTimeout(() => { lockHint.value = '' }, 2800)
}

/** 图谱驱动的学习路径推荐；逻辑与能力图谱页共用 */
const {
  blockingPrereqsOfTask, recommendation, recommendationReasonOfTask,
} = useGraphGuidance(manifest, completedTasks)

/** 本班的投放策略（学生才有；老师看课程包时没有） */
const policy = computed(() => (manifest.value as any)?.policy ?? null)
/** 整个班还没开放/已截止 */
const policyClosed = computed(() => !!policy.value?.locked)
/** 锁的原因按**浏览器本地时区**重算：后端只给 ISO，不替用户决定时区 */
const closedText = computed(() => {
  const p = policy.value
  if (!p?.locked) return ''
  const fmt = (v: string) => new Date(v).toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  const now = Date.now()
  if (p.open_at && new Date(p.open_at).getTime() > now) return `本班内容将于 ${fmt(p.open_at)} 开放`
  if (p.due_at && new Date(p.due_at).getTime() < now) return `本班本轮内容已于 ${fmt(p.due_at)} 截止`
  return p.lock_reason || ''
})


function isLevelLocked(lvNo: number): boolean {
  if (policyClosed.value) return true
  return !!levelLocks.value[String(lvNo)]
}
function lockReasonOfLevel(lv: any): string {
  if (policyClosed.value) return closedText.value || '本班内容暂未开放'
  if (isLevelLocked(lv.lv)) return `本班按顺序解锁：完成第 ${lv.lv - 1} 关后开放`
  return ''
}
/** 任务是否被锁（它所属关卡锁着） */
function isTaskLocked(id: string): boolean {
  if (policyClosed.value) return true
  const lv = levelOfTask(id)
  return !!lv && !!levelLocks.value[String(lv.lv)]
}
function levelOfTask(id: string) {
  return levels.value.find((lv: any) => (lv.tasks ?? []).some((t: any) => t.id === id)) ?? null
}

const allTaskIds = computed<string[]>(() =>
  levels.value.flatMap((lv: any) => (lv.tasks ?? []).map((t: any) => t.id))
)
const currentTask = computed<any | null>(() => {
  for (const lv of levels.value) {
    const hit = (lv.tasks ?? []).find((t: any) => t.id === activeTaskId.value)
    if (hit) return hit
  }
  return null
})
const currentStages = computed(() => stagesOf(activeTaskId.value))
const currentItems = computed<QuestionItem[]>(
  () => currentStages.value.find((s) => s.stage === activeStage.value)?.items ?? []
)

// ---------------- 阶段内作答状态 ----------------
/** 已作答的题目 id（服务端断点续做的记录 + 本次会话刚提交的） */
const answeredIds = ref<Set<string>>(new Set())
/** 「已记错且有备选」的题：锁住原地重答，只能换变式。
    这个集合必须能从服务端状态恢复 —— 只靠 session 里的 itemVerdicts 的话，
    学生按一次 F5 锁就没了，回到原题重交就是穷举。 */
const wrongLockedIds = ref<Set<string>>(new Set())
/**
 * 本次会话里刚判过的题：题目 id → verdict。
 * 只用来判断"这道题答错了且还有备选，就不能原地重做"——
 * 否则学生不刷新页面、直接点「重做」再交一次原题，防穷举等于没做。
 */
const itemVerdicts = ref<Record<string, any>>({})
/** 这道题这一轮刚答错（用了变式就不算：变式是新题） */
function itemWrongHere(it: any): boolean {
  const v = itemVerdicts.value[it.id]
  return !!v && v.correct === false
}

/**
 * 只把这一道题换成备选题，然后留在原阶段、滚回这道题。
 * 整卷一起换会把学生刚看好的其它题也改掉，序号和位置全乱。
 */
async function retryOneItem(itemId: string, idx: number): Promise<void> {
  const taskId = activeTaskId.value
  const keptStage = activeStage.value
  skipGuideOnce = true
  const m = await refreshWithRetry(itemId)
  if (!m || !taskId) {
    flashLock('换题失败，请稍后再试')
    return
  }
  await selectTask(taskId, true)
  if (stagesOf(taskId).some((s) => s.stage === keptStage)) activeStage.value = keptStage
  // 换题重做：本题所在阶段重新计时（重做路径，R2）
  resetStageTimer(taskId, keptStage)
  await nextTick()
  const nodes = document.querySelectorAll('.holo-q')
  nodes[Math.min(idx, nodes.length - 1)]?.scrollIntoView({ block: 'center', behavior: 'smooth' })
}

function redoLocked(id: string): boolean {
  const v = itemVerdicts.value[id]
  if (v) return v.correct === false && !!v.has_variant
  return wrongLockedIds.value.has(id)
}

function goStage(stage: number) {
  activeStage.value = stage
  // 进入阶段按阶段独立计时（R2）：新阶段无保存值则起算，来回去别的阶段再回来不重置
  startStageTimer(activeTaskId.value, stage)
}
const currentKp = computed<string[]>(() => {
  const map = manifest.value?.knowledge?.task_node_map ?? {}
  const ids = map[activeTaskId.value] ?? []
  const byId: Record<string, any> = {}
  for (const n of manifest.value?.knowledge?.nodes ?? []) byId[n.id] = n
  return ids.map((i) => byId[i]?.name ?? i)
})
/** 当前任务关联的知识点节点（含教材资源） */
const kpNodes = computed<any[]>(() => {
  const map = manifest.value?.knowledge?.task_node_map ?? {}
  const ids = map[activeTaskId.value] ?? []
  const byId: Record<string, any> = {}
  for (const n of manifest.value?.knowledge?.nodes ?? []) byId[n.id] = n
  return ids.map((i) => byId[i]).filter(Boolean)
})
/** 本任务关联的知识点 id（知识图谱用来定位聚焦的星球/卫星） */
const kpNodeIds = computed<string[]>(() => kpNodes.value.map((n: any) => String(n.id)))



// ---------------- 游戏化视图状态 ----------------

/** 推荐节点：前置已满足 + 能力权重最高的未通关任务（见 useGraphGuidance）。
    仍然不做硬性锁定 —— 学生愿意跳着做也行，只是把"最顺的一步"标出来。 */
type NodeState = 'done' | 'current' | 'todo'
function nodeState(id: string): NodeState {
  if (completedTasks.value.includes(id)) return 'done'
  if (id === recommendation.value.id) return 'current'
  return 'todo'
}
/** 这个节点是不是"前置还没掌握"（路径上打个提醒标记，不阻止点进去） */
function nodeBlocked(id: string): boolean {
  return !completedTasks.value.includes(id) && blockingPrereqsOfTask(id).length > 0
}
function nodeBlockedHint(id: string): string {
  const miss = blockingPrereqsOfTask(id)
  if (!miss.length) return ''
  return '前置还没掌握：' + miss.map((p) => '《' + p.name + '》').join('、')
    + '（可以先去做 ' + miss.map((p) => p.teacherTaskId).join('、') + '，不做也能进）'
}
function nodeIcon(id: string): string {
  return nodeState(id) === 'done' ? '✓' : ''
}
function doneInLevel(lv: any): number {
  return (lv.tasks ?? []).filter((t: any) => completedTasks.value.includes(t.id)).length
}
/** 关卡芯片只渲染未锁关卡：level_locks[String(lv)] === true 的隐藏，缺失/false 视为解锁 */
const visibleLevels = computed<any[]>(
  () => levels.value.filter((lv: any) => levelLocks.value[String(lv.lv)] !== true)
)
/** 关卡通过态：全部任务都在 passed_tasks（总分 ≥60），沿用 chip 的 all 类 */
function levelPassed(lv: any): boolean {
  const ts = lv.tasks ?? []
  return ts.length > 0 && ts.every((t: any) => passedTasks.value.includes(t.id))
}
/** 关卡未通过提示态：有任务作答完了但没到及格线（R1） */
function levelFailed(lv: any): boolean {
  const ts = lv.tasks ?? []
  return !levelPassed(lv) && ts.some((t: any) => completedTasks.value.includes(t.id))
}
/** 未通过任务的当前总分（task_scores；缺失时只显示「未通过」） */
function failedScoreText(lv: any): string {
  const ts = (lv.tasks ?? []).filter(
    (t: any) => completedTasks.value.includes(t.id) && !passedTasks.value.includes(t.id)
  )
  for (const t of ts) {
    const s = taskScores.value?.[t.id]
    if (typeof s === 'number') return ` ${s}/${PASS_SCORE}`
  }
  return ''
}
const currentLevel = computed<any | null>(() => {
  for (const lv of levels.value) {
    if ((lv.tasks ?? []).some((t: any) => t.id === activeTaskId.value)) return lv
  }
  return null
})

// ---------------- 左栏"这一关" ----------------
// 之前左栏把 5 关 10 个任务全铺出来，页面被拉到两屏多；现在左栏只讲当前这一关，
// 换关靠上面那排 L1..L5 芯片（一屏就能看完，鼠标不用长距离滚动）。
const activeLevelNo = ref<number>(0)
const activeLevel = computed<any | null>(
  () => levels.value.find((lv: any) => lv.lv === activeLevelNo.value) ?? currentLevel.value ?? null
)
/** 选中任务后，把左栏同步到它所属的那一关 */
watch(
  currentLevel,
  (lv: any) => {
    if (lv && lv.lv !== activeLevelNo.value) activeLevelNo.value = lv.lv
  },
  { immediate: true }
)
watch(levels, (list: any[]) => {
  if (list.length && !list.some((lv: any) => lv.lv === activeLevelNo.value)) activeLevelNo.value = list[0].lv
})
/** 换关：优先落到这一关的推荐任务，否则第一个任务 */
/** 关卡指引弹窗：每门课的每一关只弹一次（localStorage 记） */
const guideOpen = ref(false)
/** 下一次 maybeShowGuide 直接跳过：重试本关时不要拿指引遮住刚换好的题 */
let skipGuideOnce = false
function maybeShowGuide() {
  if (skipGuideOnce) {
    skipGuideOnce = false
    return
  }
  const lv = activeLevelNo.value
  if (!lv) return
  // 还没开放的班：弹"开始挑战"是自相矛盾的
  if (policyClosed.value) return
  const key = `dsh-guide-${currentCourseId.value}-${lv}`
  try {
    if (localStorage.getItem(key)) return
    localStorage.setItem(key, '1')
  } catch {
    /* 隐私模式下每次弹，不致命 */
  }
  guideOpen.value = true
}
function startFromGuide(taskId: string) {
  guideOpen.value = false
  void selectTask(taskId)
}

function selectLevel(lv: any) {
  activeLevelNo.value = lv.lv
  maybeShowGuide()
  const tasks = lv.tasks ?? []
  if (!tasks.length) return
  if (tasks.some((t: any) => t.id === activeTaskId.value)) return
  const rec = tasks.find((t: any) => t.id === recommendation.value.id)
  void selectTask((rec ?? tasks[0]).id)
}
// ---------------- AI 闯关报告 ----------------
// 老版有「AI 闯关报告」（后端 /reports/generate，只认数据库那 15 个任务）。
// 这里改成学科无关：把当前学科包 + 本题作答情况喂给已经学科化了的 /ai/chat。
const reportOpen = ref(false)
const reportBusy = ref(false)
const reportText = ref('')

// 完成一个子任务（阶段）后的弹窗：报告的入口在这里，而不是常驻顶栏
const doneOpen = ref(false)
const doneScore = ref(0)
/** 弹窗里的"答对 X / 共 Y 题"以后端返回为准（前端 wrongItems 只含本次会话错题） */
const doneCorrect = ref(0)
const doneTotal = ref(0)
const doneTaskCompleted = ref(false)
/** 完成弹窗指标小卡的"答对"：后端给了总数就显示 X/Y，否则只显示 X */
const doneCorrectText = computed(() =>
  doneTotal.value > 0 ? `${doneCorrect.value}/${doneTotal.value}` : String(doneCorrect.value)
)

/** 当前阶段之后还有没有阶段（有就弹「进入下一阶段」） */
const nextStageNo = computed<number | null>(() => {
  const sts = [...(currentStages.value || [])].sort((a: any, b: any) => a.stage - b.stage)
  const i = sts.findIndex((x: any) => x.stage === activeStage.value)
  return i >= 0 && i + 1 < sts.length ? sts[i + 1].stage : null
})
/** 同一关里的下一个子任务 */
const nextSiblingTask = computed(() => {
  const tasks = activeLevel.value?.tasks ?? []
  const i = tasks.findIndex((t: any) => t.id === activeTaskId.value)
  return i >= 0 && i + 1 < tasks.length ? tasks[i + 1].id : ''
})
const advanceLabel = computed(() => {
  if (nextStageNo.value !== null) return '进入下一阶段 →'
  if (nextSiblingTask.value || nextLevelTaskId.value) return '进入下一个子任务 →'
  return '已经是最后一项了'
})
const advanceAvailable = computed(
  () => nextStageNo.value !== null || !!(nextSiblingTask.value || nextLevelTaskId.value)
)
function advanceFromDone() {
  doneOpen.value = false
  if (nextStageNo.value !== null) {
    goStage(nextStageNo.value)
    return
  }
  const nt = nextSiblingTask.value || nextLevelTaskId.value
  if (nt) void selectTask(nt)
}


function buildReportContext(): string {
  const lv = currentLevel.value
  const stageLines = Object.keys(stageScores.value).map(
    (s) => `阶段${Number(s) + 1}: ${stageScores.value[Number(s)]} 分`
  )
  return [
    `【学科】${course.value?.name || currentCourseId.value}`,
    `【关卡】L${lv?.lv ?? ''} ${lv?.title || ''}${lv?.goal ? '：' + lv.goal : ''}`,
    `【任务】${activeTaskId.value} ${currentTask.value?.name || ''}`,
    `【知识点】${currentKp.value.join('、') || '（学科包未挂知识点）'}`,
    `【作答情况】已答 ${answeredIds.value.size}/${currentItems.value.length} 题` +
      (stageLines.length ? '；' + stageLines.join('，') : ''),
  ].join('\n')
}

/** 本次作答数据，作为报告生成的输入 */
function reportPayload() {
  const scores = Object.values(stageScores.value).filter((n) => typeof n === 'number')
  const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0
  return {
    answered: answeredIds.value.size,
    total: currentItems.value.length,
    score: Number(taskState.value?.score ?? avg) || 0,
    stage_scores: Object.fromEntries(
      Object.entries(stageScores.value).map(([k, v]) => [String(k), Number(v) || 0])
    ),
  }
}

/**
 * 报告优先落在服务端（/reports/course/{course}/{task}，按学科包隔离）。
 * 未登录 / 后端不可用时，退回直接问学科化的 /ai/chat（不落库）。
 */
async function loadReport(force = false) {
  if (!activeTaskId.value || reportBusy.value) return
  reportBusy.value = true
  reportText.value = ''
  const cid = currentCourseId.value
  const tid = activeTaskId.value
  try {
    // 1) 服务端：先取；没有就生成；force 则强制重生成
    let saved = force ? null : await getTaskReport(cid, tid)
    if (!saved) saved = await generateTaskReport(cid, tid, reportPayload(), force)
    if (saved?.report_text) {
      reportText.value = saved.report_text
      reportMeta.value = saved
      return
    }

    // 2) 兜底：直接问 AI（不落库）
    const msgs: ChatMessage[] = [
      {
        role: 'user',
        content:
          '请根据下面的数据，为这个闯关任务写一份简短的闯关报告（120-200 字，中文，用①②③分点）：' +
          '① 本次表现如何 ② 薄弱点在哪 ③ 下一步具体做什么。不要复述题目，不要直接给答案。',
      },
    ]
    let out = ''
    for await (const chunk of streamChatMessage(msgs, Number(localStorage.getItem('user_id') || '1'), {
      courseId: cid,
      taskId: tid,
      context: buildReportContext(),
    })) {
      out += chunk
      reportText.value = out
    }
  } catch {
    reportText.value = '生成失败：AI 服务暂时不可用，稍后再试。'
  } finally {
    reportBusy.value = false
  }
}

function openReportFromDone() {
  doneOpen.value = false
  openReport()
}

// ---- 报告：客观指标 + 整关报告 ----
const reportKind = ref<'task' | 'level'>('task')
const reportMeta = ref<any>(null)
const levelReport = ref<any>(null)
const levelBusy = ref(false)

/** 当前任务是否已通关（决定左栏报告入口是灰还是绿） */
const taskDone = computed(() => !!activeTaskId.value && completedTasks.value.includes(activeTaskId.value))
/** 本关所有子任务都完成了才能生成本关综合报告 */
const levelAllDone = computed(() => {
  const ts = activeLevel.value?.tasks || []
  return ts.length > 0 && ts.every((t: any) => completedTasks.value.includes(t.id))
})

const activeReport = computed(() => (reportKind.value === 'level' ? levelReport.value : reportMeta.value))
const activeReportText = computed(() =>
  reportKind.value === 'level' ? levelReport.value?.report_text || '' : reportText.value
)

function fmtDuration(sec?: number): string {
  const n = Number(sec || 0)
  if (n <= 0) return '—'
  const m = Math.floor(n / 60)
  const r = n % 60
  return m ? `${m}分${r}秒` : `${r}秒`
}
/** 报告"本次用时"：服务端 meta 缺 duration_sec（AI 兜底报告 meta 为 null）时退回本地计时。
 *  taskStartedAt 存在 localStorage，学生中途刷新也不清零。 */
const durationText = computed(() => {
  const remote = Number(activeReport.value?.duration_sec || 0)
  if (remote > 0) return fmtDuration(remote)
  if (taskStartedAt.value > 0) {
    return fmtDuration(Math.max(1, Math.round((Date.now() - taskStartedAt.value) / 1000)))
  }
  return '—'
})

/** 完成弹窗"用时"：按本阶段独立计时（R2），与报告的任务级 durationText 分离 */
const stageDurationText = computed(() => {
  if (stageStartedAt.value > 0) {
    return fmtDuration(Math.max(1, Math.round((Date.now() - stageStartedAt.value) / 1000)))
  }
  return '—'
})
const wrongText = computed(() => {
  const v = activeReport.value?.wrong_count
  return typeof v === 'number' ? `${v} 次` : '—'
})
const compositeText = computed(() => {
  const v = activeReport.value?.composite
  return typeof v === 'number' ? String(v) : '—'
})

/** 下一关的第一个任务；没有下一关就是空 */
const nextLevelTaskId = computed(() => {
  const list = levels.value || []
  const idx = list.findIndex((l: any) => l.lv === activeLevel.value?.lv)
  return list[idx + 1]?.tasks?.[0]?.id || ''
})
function goNextLevel() {
  if (!nextLevelTaskId.value) return
  reportOpen.value = false
  void selectTask(nextLevelTaskId.value)
}

async function openLevelReport() {
  const lv = activeLevel.value
  if (!lv) return
  reportKind.value = 'level'
  reportOpen.value = true
  levelBusy.value = true
  try {
    let r = await getLevelReport(currentCourseId.value, lv.lv)
    if (!r) r = await generateLevelReport(currentCourseId.value, lv.lv)
    levelReport.value = r
  } finally {
    levelBusy.value = false
  }
}

function regenCurrent() {
  if (reportKind.value === 'level') {
    const lv = activeLevel.value
    if (!lv) return
    levelBusy.value = true
    void generateLevelReport(currentCourseId.value, lv.lv, true)
      .then((r) => { levelReport.value = r })
      .finally(() => { levelBusy.value = false })
    return
  }
  regenReport()
}

/** 当前报告针对哪个任务（左栏可以点开本关任意一个已完成任务的报告） */
const reportTargetTask = ref('')
const reportTaskName = computed(() => {
  const tid = reportTargetTask.value
  if (!tid) return ''
  const t = (activeLevel.value?.tasks || []).find((x: any) => x.id === tid)
  return t?.name || tid
})

/** 打开某个任务的报告：先取服务端，没有再现场生成 */
async function openTaskReport(taskId: string) {
  if (!taskId) return
  reportTargetTask.value = taskId
  reportKind.value = 'task'
  reportOpen.value = true
  reportText.value = ''
  reportMeta.value = null
  reportBusy.value = true
  try {
    let r = await getTaskReport(currentCourseId.value, taskId)
    if (!r) {
      const st: any = await getTaskState(currentCourseId.value, taskId).catch(() => null)
      const stages: any[] = (manifest.value as any)?.stages?.[taskId] ?? []
      const total = stages.reduce((n: number, x: any) => n + (x.items?.length || 0), 0)
      r = await generateTaskReport(currentCourseId.value, taskId, {
        answered: st?.answers?.length ?? 0,
        total,
        score: Number(st?.score ?? 0),
        stage_scores: {},
      })
    }
    reportText.value = r?.report_text || ''
    reportMeta.value = r
  } finally {
    reportBusy.value = false
  }
}

function openReport() {
  void openTaskReport(activeTaskId.value)
}

function regenReport() {
  void loadReport(true)
}

// 换任务时把上一题的报告清掉，避免串题
watch(activeTaskId, () => {
  reportText.value = ''
  reportMeta.value = null
  reportKind.value = 'task'
  levelReport.value = null
  reportTargetTask.value = ''
  reportOpen.value = false
  doneOpen.value = false
  wrongItems.value = []
  practiceOpen.value = false
})

/** 左栏两个页签：关卡介绍 / AI助学（对齐参考站 challenge 页） */
const sideTab = ref<'intro' | 'ai'>('intro')

/** 任务行右侧的状态标记：已通关 ✓ / 前置未掌握 ! / 推荐 */
function nodeMark(id: string): string {
  if (nodeState(id) === 'done') return '✓'
  if (nodeBlocked(id)) return '!'
  if (nodeState(id) === 'current') return '推荐'
  return ''
}

/**
 * 「本关卡能提升的赛证研岗匹配度」—— 参考站左栏那 2×2 卡片。
 *
 * 学科无关的算法：本关所有任务的 task_ability 落在哪些能力维度上，
 * 再看每个 5C 目标要求哪些维度，命中比例就是这一关对这个目标的匹配度。
 * 学科包只要写了 task_ability 与 outcomes，这条就自动成立。
 */
/** 5C 分类形制（与能力页同源）：图标 + 低饱和配色由前端固定 */
const C5_STYLE: Record<string, { icon: any; color: string }> = {
  course: { icon: BookOpen, color: '#2a4ecc' },
  competition: { icon: Trophy, color: '#b45309' },
  certificate: { icon: Award, color: '#15803d' },
  research: { icon: FlaskConical, color: '#0e7490' },
  position: { icon: Briefcase, color: '#475569' },
}

const levelOutcomeCats = computed<any[]>(() => {
  const lv = activeLevel.value
  if (!lv) return []
  const ta = manifest.value?.task_ability ?? {}
  const catsMeta: Record<string, any> = manifest.value?.categories ?? {}
  const outcomes: any[] = manifest.value?.outcomes ?? []
  const dimsOfLevel = new Set<string>()
  for (const t of lv.tasks ?? []) {
    for (const d of Object.keys(ta[t.id] ?? {})) dimsOfLevel.add(d)
  }
  if (!dimsOfLevel.size) return []
  return Object.keys(catsMeta)
    .map((id) => {
      const items = outcomes
        .filter((o: any) => o.category === id)
        .map((o: any) => {
          const req = Object.keys(o.requirements ?? {})
          const hit = req.filter((d) => dimsOfLevel.has(d)).length
          return { id: o.id, title: o.title, match: req.length ? Math.round((hit / req.length) * 100) : 0 }
        })
        .filter((o: any) => o.match > 0)
        .sort((a: any, b: any) => b.match - a.match)
        .slice(0, 2)
      const st = C5_STYLE[id] ?? { icon: Circle, color: '#5f6b80' }
      return {
        id,
        label: catsMeta[id]?.label || id,
        icon: st.icon,
        color: st.color,
        items,
        best: items.length ? items[0].match : 0,
      }
    })
    .filter((c) => c.items.length && !/课程/.test(String(c.label)))
    .sort((a, b) => b.best - a.best)
    .slice(0, 4)
})

/** 通关奖励：学科包里 reward 既可能是数字，也可能是 {base, bonus}，别把对象直接渲染出来 */
// ---------------- 老师就地编辑任务头 ----------------
/** 复用上面的 isTeacher（基于 userStore），学生看不到任何编辑入口 */
const editField = ref<'' | 'name' | 'desc'>('')
const editValue = ref('')
const savingTask = ref(false)

function startEditTask(field: 'name' | 'desc', val: string) {
  if (!isTeacher.value) return
  editField.value = field
  editValue.value = val || ''
}

async function commitTaskEdit() {
  const t = currentTask.value as any
  if (!t || !editField.value) return
  const v = editValue.value.trim()
  if (editField.value === 'name' && v) t.name = v
  if (editField.value === 'desc') t.description = v
  editField.value = ''
  savingTask.value = true
  try {
    await saveLevels(currentCourseId.value, levels.value as any)
  } catch (e: any) {
    alert(e?.response?.data?.detail || '保存失败')
    await reload?.()
  } finally {
    savingTask.value = false
  }
}

/** 关卡名：学生能看到，老师就必须能改 */
async function editLevelTitle() {
  if (!isTeacher.value) return
  const lv = levels.value.find((l: any) => l.lv === currentLevel.value?.lv)
  if (!lv) return
  const v = window.prompt('关卡名称', lv.title || '')
  if (v === null || !v.trim()) return
  lv.title = v.trim()
  savingTask.value = true
  try {
    await saveLevels(currentCourseId.value, levels.value as any)
  } catch (e: any) {
    alert(e?.response?.data?.detail || '保存失败')
  } finally {
    savingTask.value = false
  }
}

/** 奖励用 prompt 改，避免在窄头卡里再塞输入框 */
async function editReward() {
  if (!isTeacher.value) return
  const t = currentTask.value as any
  if (!t) return
  const cur = typeof t.reward === 'number' ? t.reward : Number(t.reward?.base ?? 100)
  const v = window.prompt('设置通关积分（基准分）', String(cur))
  if (v === null) return
  const n = parseInt(v, 10)
  if (isNaN(n) || n < 0) return
  t.reward = { base: n, bonus: 0 }
  savingTask.value = true
  try {
    await saveLevels(currentCourseId.value, levels.value as any)
  } catch (e: any) {
    alert(e?.response?.data?.detail || '保存失败')
  } finally {
    savingTask.value = false
  }
}

const rewardText = computed<string>(() => {
  const r = currentTask.value?.reward
  if (r === null || r === undefined) return ''
  if (typeof r === 'number') return '通关 +' + r + ' 积分'
  const base = Number(r.base) || 0
  const bonus = Number(r.bonus) || 0
  if (!base && !bonus) return ''
  return '通关 +' + (base + bonus) + ' 积分' + (bonus ? '（基准 ' + base + ' + 奖励 ' + bonus + '）' : '')
})

const nextTaskId = computed<string>(() => {
  const i = allTaskIds.value.indexOf(activeTaskId.value)
  return i >= 0 && i + 1 < allTaskIds.value.length ? allTaskIds.value[i + 1] : ''
})
function goNextTask() {
  if (nextTaskId.value) void selectTask(nextTaskId.value)
}
/** 收起结算面板，滚到第一道还没答的题 */
function backToAnswer() {
  lastResult.value = null
  const it = currentItems.value.find((x) => !answeredIds.value.has(x.id))
  if (!it) return
  nextTick(() => {
    document.getElementById('q-' + it.id)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
}
function starsOf(n: number): number[] {
  return Array.from({ length: Math.max(0, n) }, (_, i) => i + 1)
}

/** 通关彩带：24 片纯 CSS 粒子，参数由下标伪随机生成（不需要随机库） */
const celebrate = ref(false)
const CONFETTI_COLORS = ['#111827', '#6B7280', '#6B7280', '#374151', '#fb7185']
const confetti = computed(() =>
  Array.from({ length: 24 }, (_, i) => {
    const left = (i * 41) % 100
    const delay = ((i * 137) % 500) / 1000
    const dur = 1.8 + ((i * 53) % 90) / 100
    const rot = (i * 47) % 360
    const drift = ((i * 29) % 80) - 40
    return {
      i,
      style:
        'left:' + left + '%; background:' + CONFETTI_COLORS[i % CONFETTI_COLORS.length] +
        '; animation-delay:' + delay + 's; animation-duration:' + dur + 's; transform: rotate(' + rot +
        'deg); --drift:' + drift + 'px',
    }
  })
)
let celebrateTimer: ReturnType<typeof setTimeout> | null = null
function fireCelebrate() {
  celebrate.value = true
  if (celebrateTimer) clearTimeout(celebrateTimer)
  celebrateTimer = setTimeout(() => (celebrate.value = false), 2600)
}

// ---------------- 数据加载 ----------------


async function loadCourses() {
  try {
    const res = await getCourses()
    courses.value = res.courses ?? []
  } catch {
    courses.value = []
  }
}

async function loadProgress() {
  if (!manifest.value) return
  try {
    const p = await getProgress(currentCourseId.value)
    completedTasks.value = p.completed_tasks ?? []
    passedTasks.value = p.passed_tasks ?? []
    progressStageScores.value = p.stage_scores ?? {}
    taskScores.value = p.task_scores ?? {}
    rewardScore.value = p.reward_score ?? null
    levelLocks.value = (p as any).level_locks ?? {}
  } catch {
    completedTasks.value = []
    passedTasks.value = []
    progressStageScores.value = {}
    taskScores.value = {}
    rewardScore.value = null
    levelLocks.value = {}
  }
}

/**
 * 本次闯关的开始时间。存在 localStorage 里，刷新页面也不清零 ——
 * 否则学生中途刷新一次，报告里的"用时"就只剩最后几分钟了。
 */
const taskStartedAt = ref(0)

function timerKey(taskId: string): string {
  let uid = '0'
  try { uid = localStorage.getItem('user_id') || '0' } catch { /* 隐私模式 */ }
  return `dsh-task-start-${uid}-${currentCourseId.value}-${taskId}`
}
function startTaskTimer(taskId: string) {
  const key = timerKey(taskId)
  // sessionStorage：同一标签页刷新不丢（断点续做），关标签页/隔天重开自动重新起算——
  // localStorage 永不过期会把"14 天前进过"算成 21000+ 分钟的荒谬用时
  let saved = 0
  try { saved = Number(sessionStorage.getItem(key) || 0) } catch { /* 隐私模式 */ }
  taskStartedAt.value = saved > 0 ? saved : Date.now()
  if (!saved) { try { sessionStorage.setItem(key, String(taskStartedAt.value)) } catch { /* 隐私模式 */ } }
}
function resetTaskTimer(taskId: string) {
  try { sessionStorage.removeItem(timerKey(taskId)) } catch { /* 隐私模式 */ }
  taskStartedAt.value = Date.now()
}

/** 阶段级计时起点（R2）：完成弹窗"用时"按本阶段独立起算，键含 stage，sessionStorage 持久化
 *  （刷新不丢、关标签页重置）；报告里的任务级 durationText 口径不变。 */
const stageStartedAt = ref(0)

function stageTimerKey(taskId: string, stage: number): string {
  let uid = '0'
  try { uid = localStorage.getItem('user_id') || '0' } catch { /* 隐私模式 */ }
  return `dsh-stage-start-${uid}-${currentCourseId.value}-${taskId}-${stage}`
}

function startStageTimer(taskId: string, stage: number) {
  if (!taskId) return
  const key = stageTimerKey(taskId, stage)
  let saved = 0
  try { saved = Number(sessionStorage.getItem(key) || 0) } catch { /* 隐私模式 */ }
  stageStartedAt.value = saved > 0 ? saved : Date.now()
  if (!saved) { try { sessionStorage.setItem(key, String(stageStartedAt.value)) } catch { /* 隐私模式 */ } }
}

/** 重做路径（retryStage / retryOneItem）：清掉保存的起点，从现在重新起算 */
function resetStageTimer(taskId: string, stage: number) {
  try { sessionStorage.removeItem(stageTimerKey(taskId, stage)) } catch { /* 隐私模式 */ }
  stageStartedAt.value = Date.now()
}

async function selectTask(taskId: string, force = false) {
  // 幂等：已经停在这个任务上就什么都不做。
  // 之前重复点同一个任务会走「清空 → 异步拉状态 → 回填」，两次调用交错时
  // 后一次的清空会盖掉前一次刚回填的作答，页头变成 "0/5 已作答" 而题目是空白的。
  // 需要强制重拉（例如重试本关换了题）时传 force=true。
  if (!force && activeTaskId.value === taskId) return
  const lv = levelOfTask(taskId)
  if (lv && isLevelLocked(lv.lv)) {
    flashLock(lockReasonOfLevel(lv))
    return
  }
  if (!lv && policyClosed.value) {
    flashLock(closedText.value || '本班内容暂未开放')
    return
  }
  activeTaskId.value = taskId
  startTaskTimer(taskId)
  const sts = stagesOf(taskId)
  activeStage.value = sts.length ? Math.min(...sts.map((s) => s.stage)) : 0
  // 阶段计时（R2）：换任务进入首阶段即起算；force 是重做路径，计时清零重来
  if (force) resetStageTimer(taskId, activeStage.value)
  else startStageTimer(taskId, activeStage.value)
  lastResult.value = null
  savedAnswers.value = {}
  stageScores.value = {}
  answeredIds.value = new Set()
  variantPassedIds.value = new Set()
  wrongLockedIds.value = new Set()
  itemVerdicts.value = {}
  wrongItems.value = []
  taskState.value = null
  try {
    const st = await getTaskState(currentCourseId.value, taskId)
    // 竞态守卫：await 期间若已切到别的任务，丢弃旧响应，避免串答案/串分数
    if (activeTaskId.value !== taskId) return
    taskState.value = st
    const byItem: Record<string, any> = {}
    const sScores: Record<number, number> = {}
    const answered = new Set<string>()
    const locked = new Set<string>()
    const wrongs: string[] = []
    for (const a of st.answers ?? []) {
      // shown_item_id = 当时实际呈现给学生的题（答的是变式题时是变式 id）。
      // 只有"呈现的就是这道题"才回填作答：把变式题的答案回填到原题上，
      // 学生会看到自己没写过的作答，以为系统串题了。
      const shown = a.shown_item_id ?? a.item_id
      const hasAlt = !!(a as any).has_variant
      if (a.is_correct === false) {
        // 答错**一律不算已作答**：这一轮要么下发换好的变式题、要么允许原地重做。
        // 算成已作答的话，页头会写 "5/5 已作答" 而题目全是空白，学生无从下手。
        wrongs.push(a.item_id)
        // 这一轮下发的若仍是原题（没备选，或轮换回到原题），锁住原地重答：
        // 解析已经给过，改个选项再交就是穷举。
        if (shown === a.item_id && hasAlt) {
          answered.add(a.item_id)
          locked.add(a.item_id)
        }
      } else {
        if (shown === a.item_id) byItem[a.item_id] = a.answer
        answered.add(shown)
        // 上次答的是变式题且答对了 → 原题这轮恢复下发，但它已经算通过。
        if (shown !== a.item_id) answered.add(a.item_id)
        if (shown !== a.item_id) variantPassedIds.value.add(a.item_id)
      }
      if (a.score > 0) sScores[a.stage] = Math.max(sScores[a.stage] ?? 0, a.score)
    }
    savedAnswers.value = byItem
    stageScores.value = sScores
    answeredIds.value = answered
    wrongLockedIds.value = locked
    // 错题名单也要能从服务端恢复，否则刷新后「重试本关」入口直接消失
    wrongItems.value = wrongs
  } catch {
    /* 未登录或无记录：保持空态 */
  }
}

/** 本阶段做错的题（按提交顺序）；用来决定要不要露出「同类再练」入口 */
const wrongItems = ref<string[]>([])

/** 把错题按"这一轮能不能换"分类，练习提示条据此决定给不给按钮。
 *  - retryable：本轮仍在列表里、且原题配了备选 → 点了真会换题
 *  - swapped：本轮已经被变式顶替（列表里找不到原题，但能找到 retry_of 指向它）
 *  - 其余（plain）：题库没配备选，换了也还是同一道
 */
const wrongInfo = computed(() => {
  // 只看**本轮这次会话**答错的题（itemVerdicts），不看服务端恢复的历史错题。
  // 用历史错题会让"什么都没做"的页面一进来就写着"有 N 道没做对"——
  // 那些题上一轮就已经被换成变式了，本轮它们是全新的题，还没开始做。
  const items = currentItems.value as any[]
  const byId = new Map(items.map((i) => [i.id, i]))
  let retryable = 0
  let plain = 0
  for (const [id, v] of Object.entries(itemVerdicts.value)) {
    if (!v || v.correct !== false) continue
    const shown = byId.get(id)
    if (!shown) continue
    if (shown.has_variant) retryable += 1
    else plain += 1
  }
  return { retryable, plain, total: retryable + plain }
})
const practiceOpen = ref(false)
const practiceSource = ref('')

function openPractice(itemId?: string): void {
  const target = itemId || wrongItems.value[wrongItems.value.length - 1]
  if (!target) return
  practiceSource.value = target
  practiceOpen.value = true
}

// ---------------- 阶段级提交（R1：每阶段一个提交，草稿暂存，统一判分下发） ----------------

function draftStageKey(stage: number): string {
  let uid = '0'
  try { uid = localStorage.getItem('user_id') || '0' } catch { /* 隐私模式 */ }
  return `dsh-stage-draft-${uid}-${currentCourseId.value}-${activeTaskId.value}-${stage}`
}

function saveStageDraft() {
  try {
    localStorage.setItem(draftStageKey(activeStage.value), JSON.stringify(stageAnswers.value))
  } catch { /* 隐私模式 */ }
}

function clearStageDraft(stage: number) {
  try { localStorage.removeItem(draftStageKey(stage)) } catch { /* 隐私模式 */ }
}

/** 整任务重做前清掉该任务所有阶段的本地草稿，否则恢复时旧作答会被草稿填回来 */
function clearTaskDrafts(taskId: string) {
  let uid = '0'
  try { uid = localStorage.getItem('user_id') || '0' } catch { /* 隐私模式 */ }
  for (const s of stagesOf(taskId)) {
    try {
      localStorage.removeItem(`dsh-stage-draft-${uid}-${currentCourseId.value}-${taskId}-${s.stage}`)
    } catch { /* 隐私模式 */ }
  }
}

function loadStageDraft(stage: number): Record<string, any> | null {
  try {
    const raw = localStorage.getItem(draftStageKey(stage))
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

/**
 * 进入阶段（切任务 / 切阶段 / 服务端作答恢复）时合成本阶段作答：
 * localStorage 草稿优先，服务端 savedAnswers 兜底；清单里没有的题（换题后）丢弃。
 */
function initStageAnswers() {
  const draft = loadStageDraft(activeStage.value)
  const next: Record<string, any> = {}
  for (const it of currentItems.value) {
    const d = draft?.[it.id]
    const s = savedAnswers.value[it.id]
    const v = d !== undefined && d !== null ? d : s
    if (v !== undefined && v !== null) next[it.id] = v
  }
  stageAnswers.value = next
}

watch([activeTaskId, activeStage, savedAnswers], () => {
  stageLocked.value = false
  stageVerdicts.value = {}
  submitError.value = ''
  initStageAnswers()
})

/** 子组件作答变化实时上报：更新聚合 + 写草稿（提交后锁定，不再接受上报） */
function onAnswerChange(itemId: string, value: any) {
  if (stageLocked.value) return
  if (value === undefined || value === null) delete stageAnswers.value[itemId]
  else stageAnswers.value[itemId] = value
  saveStageDraft()
}

/** 这道题是否算「已作答」：有本地作答，或服务端已处理过（变式通过 / 锁定错题） */
/** 已作答口径（阶段级提交）：锁定错题与变式通过算定局，其余只看当前作答——
 *  清空某题作答必须立即减计数，不能用历史 answeredIds 兜底（否则"取消一道题"计数不减） */
const variantPassedIds = ref<Set<string>>(new Set())
function isItemAnswered(it: QuestionItem): boolean {
  if (redoLocked(it.id)) return true
  if (variantPassedIds.value.has(it.id)) return true
  return !isAnswerEmpty(stageAnswers.value[it.id])
}

const stageAnsweredCount = computed(() => currentItems.value.filter(isItemAnswered).length)

const canSubmitStage = computed(
  () =>
    currentItems.value.length > 0 &&
    !policyClosed.value &&
    !stageLocked.value &&
    !submittingStage.value &&
    stageAnsweredCount.value === currentItems.value.length
)

/** 提交本阶段：全部作答一次性 POST，返回后统一下发 verdicts 并按现有流程弹完成弹窗 */
async function submitCurrentStage() {
  if (!canSubmitStage.value || !activeTaskId.value) return
  const taskId = activeTaskId.value
  const stage = activeStage.value
  // 锁定错题（redoLocked）不允许重交：本地无它的作答，不进 answers，后端保留原判
  const answers: Record<string, any> = {}
  for (const it of currentItems.value) {
    const a = stageAnswers.value[it.id]
    if (!isAnswerEmpty(a)) answers[it.id] = a
  }
  if (!Object.keys(answers).length) return
  submittingStage.value = true
  submitError.value = ''
  try {
    const res = await submitStage(
      currentCourseId.value,
      taskId,
      stage,
      answers,
      Date.now() - (taskStartedAt.value || Date.now())
    )
    // await 期间切了任务/阶段：旧响应作废，避免 verdict/分数串阶段
    if (activeTaskId.value !== taskId || activeStage.value !== stage) return
    applyStageResult(res)
  } catch (e: any) {
    submitError.value =
      e?.response?.data?.detail || e?.response?.data?.message || e?.message || '提交失败，请稍后重试'
  } finally {
    submittingStage.value = false
  }
}

/** 阶段提交结果落地：下发 verdicts、锁定整阶段、同步分数快照、删草稿、弹完成弹窗 */
function applyStageResult(res: StageSubmitResult) {
  const items = currentItems.value
  // 后端保证 verdict.item_id = 本轮渲染题 id，直接按清单题 id 映射下发
  const verdictMap: Record<string, Verdict> = {}
  const wrongs: string[] = []
  for (const v of res.verdicts ?? []) {
    verdictMap[v.item_id] = v
    if (v.correct === false) wrongs.push(v.item_id)
  }
  stageVerdicts.value = verdictMap
  stageLocked.value = true
  itemVerdicts.value = verdictMap
  wrongItems.value = wrongs
  answeredIds.value = new Set([...answeredIds.value, ...items.map((it) => it.id)])
  stageScores.value = { ...stageScores.value, ...(res.stage_scores ?? {}) }
  // R3：提交响应的 stage_scores 同步合并进服务端快照，切阶段往返时解锁状态才稳定
  progressStageScores.value = {
    ...progressStageScores.value,
    [activeTaskId.value]: {
      ...(progressStageScores.value[activeTaskId.value] ?? {}),
      ...(res.stage_scores ?? {}),
    },
  }
  lastResult.value = res
  clearStageDraft(activeStage.value)
  void loadProgress()
  if (res.task_completed) {
    taskState.value = { ...(taskState.value ?? {}), completed: true, score: res.task_score }
    fireCelebrate()
    resetTaskTimer(activeTaskId.value)
  }
  // 有错题时把第一道错题的「换题重做」滚到眼前：它长在解析下方，题长时在视口外，
  // 弹窗点「留在此页」关掉后立即可见，不会以为"系统没给重做入口"。
  if (wrongs.length) {
    nextTick(() => {
      document
        .querySelector(`#q-${CSS.escape(wrongs[0])} .holo-q-retry`)
        ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    })
  }
  doneScore.value = Number(res.stage_score ?? 0)
  doneCorrect.value = Number((res as any).stage_correct ?? 0)
  doneTotal.value = Number((res as any).stage_total ?? items.length)
  doneTaskCompleted.value = !!res.task_completed
  doneOpen.value = true
}

/**
 * 重试本关：错题在服务端已经记下「最近一次作答错误」，
 * 重新拉清单时这些题会被换成同考点的备选（变式）题。
 *
 * 为什么必须重新拉清单而不是本地清空作答：题库内容由 manifest 决定，
 * 不重拉就还是原题，学生把上次的答案再点一遍就过了，换题等于没做。
 */
async function retryStage() {
  doneOpen.value = false
  const taskId = activeTaskId.value
  const keptStage = activeStage.value
  // 学生已经在做这一关了，重试不该再弹一次关卡指引（遮罩会把刚换好的题盖住）
  const lvNo = activeLevelNo.value
  if (lvNo) {
    try { localStorage.setItem(`dsh-guide-${currentCourseId.value}-${lvNo}`, '1') } catch { /* 隐私模式 */ }
  }
  skipGuideOnce = true
  // R2：整任务重做先清空服务端该任务的作答与通关记录，再重载任务——旧答案不回填，
  // 学生从空白重新作答。清空失败就不重载，否则旧答案会被 savedAnswers 回填回来。
  try {
    await api.delete(
      `/submit/${encodeURIComponent(currentCourseId.value)}/${encodeURIComponent(taskId)}/state`
    )
  } catch (e: any) {
    flashLock(e?.response?.data?.detail || '清空作答失败，请稍后再试')
    return
  }
  clearTaskDrafts(taskId)
  const beforeIds = currentItems.value.map((i: any) => i.id).join('|')
  await reload()
  if (!taskId) return
  // force：题库已经换成变式题，必须重新拉一次状态/清单
  await selectTask(taskId, true)
  // 错题可能在第 3 阶段：重试后留在原阶段，别把学生甩回第一阶段重找位置
  if (stagesOf(taskId).some((s) => s.stage === keptStage)) activeStage.value = keptStage
  // 整任务重做：本阶段计时清零重来（R2）
  resetStageTimer(taskId, keptStage)
  // 清单一条没换（题库没配备选）时给个回执，否则按钮点下去毫无反馈，
  // 学生会以为坏了、反复点。
  const afterIds = currentItems.value.map((i: any) => i.id).join('|')
  if (beforeIds === afterIds) {
    flashLock('这几道题题库里还没有备选题，已经是同一道题；先看解析或做「同类再练」')
  }
}

async function reload() {
  await refresh()
  await afterManifest()
}

async function afterManifest() {
  await Promise.all([loadProgress(), loadCourses()])
  // 默认落到"推荐任务"（前置已满足 + 能力权重最高），而不是死板的第一个任务；
  // 能力图谱页点「去补 X」时会带上 ?task=xxx 直接定位。
  const wanted = typeof route.query.task === 'string' ? route.query.task : ''
  const target = wanted && allTaskIds.value.includes(wanted)
    ? wanted
    : (recommendation.value.id || allTaskIds.value[0])
  if (!activeTaskId.value && target && !policyClosed.value) await selectTask(target)
  maybeShowGuide()
}

// 深链 /play/:courseId
watch(
  () => route.params.courseId,
  (id) => {
    if (typeof id === 'string' && id && id !== currentCourseId.value) {
      void (async () => {
        await switchCourse(id)
        // 换课必须清空上一课的任务选择：afterManifest 仅在 activeTaskId 为空时
        // 才重新选课，否则会残留旧课 task id，题目全空而提交却走新课 courseId。
        activeTaskId.value = ''
        await afterManifest()
      })()
    }
  }
)

onMounted(async () => {
  await loadCourses()
  const fromRoute = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  await load(fromRoute || undefined)
  await afterManifest()
  // 预取「教材知识图谱」页组件：Vite 首次按需编译整页会在点击时卡住几秒，
  // 学生读题时后台编译好，点 KG 按钮就能秒开（只加载模块，不执行组件）。
  setTimeout(() => { import('@/views/BookGraphView.vue').catch(() => {}) }, 900)
})

/* ==========================================================================
   全息挑战视图的视图模型（对标 open2_3d/ChallengeView.vue）
   只做「把课程包数据摆成参考组件的样子」，不写死任何一门课：
     - 顶栏标题      <- course.name
     - 业务场景      <- task.description / level.goal
     - 三阶段页签    <- stages[taskId] 的编号；无阶段数据时给通用档位占位
     - 题目头        <- stages[taskId][stage].title / .description
     - 卡片库        <- fill_blank 题的 payload.blanks[].accept
     - 5C 四宫格     <- levelOutcomeCats，缺 outcomes 时按本关完成度兜底
   ========================================================================== */
const holoTitle = computed(() => {
  const c: any = course.value ?? {}
  return `基于能力图谱的${c.name || '课程'}闯关智能体`
})

const holoScene = computed(() => {
  const raw = String(currentTask.value?.description ?? '').trim().replace(/^【业务场景】\s*/, '')
  if (raw) return raw
  const goal = String(activeLevel.value?.goal ?? '').trim()
  return goal || '本任务尚未配置场景，可先在「关卡任务」里补充任务描述。'
})

/** 参考站 .stage-nav 固定「基础 / 进阶 / 挑战」三档；档位名是通用难度，不是学科内容。
 *  有几个阶段、每阶段多少题，仍由 pack.stages 决定；没有阶段数据时给三个灰档占位。 */
const HOLO_STAGE_LABELS = ['基础', '进阶', '挑战']
/**
 * 前端复算 stage_locks（与后端 learning.stage_locks 同语义，只做显示层过滤，
 * 绕过由后端提交守卫 403 拦截）：按升序遍历该任务保留阶段，第一个保留阶段
 * （stage 0）永不锁；某阶段锁定 ⇔ 它之前最近的未锁保留阶段得分 < 及格线
 * （逐级传递：基础未过则进阶、挑战全锁）。stage_scores 缺失视为全解锁。
 */
function lockedStageNos(taskId: string): Set<number> {
  const out = new Set<number>()
  // R3：本地实时分数（stageScores，提交响应即时更新）优先，缺项回落服务端快照——
  // 只看快照时，「基础→进阶→基础」往返会因快照未及时刷新把进阶 tab 误锁回去
  const scores: Record<string, number> = { ...(progressStageScores.value[taskId] ?? {}) }
  for (const [k, v] of Object.entries(stageScores.value)) {
    if (typeof v === 'number') scores[String(k)] = v
  }
  let lastScore: number | null = null
  const sts = [...(currentStages.value || [])].sort((a: any, b: any) => a.stage - b.stage)
  for (const s of sts) {
    const sc = Number(scores[String(s.stage)] ?? 0)
    if (lastScore === null) {
      lastScore = sc
      continue
    }
    if (lastScore < PASS_SCORE) out.add(s.stage)
    else lastScore = sc
  }
  return out
}
const holoStages = computed(() => {
  const locked = lockedStageNos(activeTaskId.value)
  const real = [...currentStages.value]
    .sort((a: any, b: any) => a.stage - b.stage)
    .filter((s: any) => !locked.has(s.stage))
  const out = real.map((s: any, i: number) => ({
    stage: s.stage,
    label: HOLO_STAGE_LABELS[i] || s.title || `阶段 ${i + 1}`,
    placeholder: false,
  }))
  // 参考站固定「基础 / 进阶 / 挑战」三档：课程包阶段不足三档时补灰档占位，
  // 页签才不会塌成窄窄一条。占位档 disabled，不产生假阶段数据。
  // 但班级投放限定只做前 N 段时不补：否则学生看到一个本班永远不会做的"挑战"。
  if (policy.value?.stage_limit) return out
  while (out.length < HOLO_STAGE_LABELS.length) {
    const i = out.length
    out.push({ stage: 100 + i, label: HOLO_STAGE_LABELS[i], placeholder: true })
  }
  return out
})
// activeStage 落在被隐藏阶段时回退为第一个可见阶段
watch(holoStages, (tabs) => {
  const real = tabs.filter((s) => !s.placeholder)
  if (!real.length) return
  if (!real.some((s) => s.stage === activeStage.value)) activeStage.value = real[0].stage
})

const activeStageDef = computed<any>(
  () => currentStages.value.find((x: any) => x.stage === activeStage.value) ?? null
)
const holoStageTitle = computed(() =>
  activeStageDef.value?.title || (currentItems.value.length ? '本阶段题目' : '本阶段暂无题目')
)
const holoStageDesc = computed(() => {
  if (!currentItems.value.length) return '本阶段暂无题目，可切换左侧任务，或由老师在「关卡任务」里添加。'
  return activeStageDef.value?.description || '完成下面的题目后提交，系统会即时判分。'
})



const HOLO_C5: Record<string, { label: string; emoji: string; color: string }> = {
  position: { label: '岗位', emoji: '💼', color: '#dc2626' },
  competition: { label: '竞赛', emoji: '🏆', color: '#f59e0b' },
  certificate: { label: '证书', emoji: '🎖️', color: '#7c3aed' },
  research: { label: '科研', emoji: '🔬', color: '#0891b2' },
}
const holoMatchCats = computed<any[]>(() => {
  const real = levelOutcomeCats.value
  const byId = new Map<string, any>(real.map((c: any) => [String(c.id), c]))
  const outcomes: any[] = (manifest.value as any)?.outcomes ?? []
  const cats: any = (manifest.value as any)?.categories ?? {}
  const lv: any = activeLevel.value
  const total = (lv?.tasks ?? []).length || 1
  const donePct = lv ? Math.round((doneInLevel(lv) / total) * 100) : 0
  return Object.keys(HOLO_C5).map((id) => {
    const meta = HOLO_C5[id]
    const found: any = byId.get(id)
    let items: any[] = found?.items ?? []
    if (!items.length) {
      const os = outcomes.filter((o: any) => o.category === id).slice(0, 2)
      items = os.length
        ? os.map((o: any, i: number) => ({
            id: o.id, title: o.title,
            match: i === 0 ? donePct : Math.round(donePct * 0.6),
          }))
        : [
            { id: id + '-p', title: '本关能力达成', match: donePct },
            { id: id + '-e', title: '关联成果待配置', match: 0 },
          ]
    }
    return {
      id,
      label: cats[id]?.label || meta.label,
      emoji: meta.emoji,
      color: meta.color,
      items: items.slice(0, 2),
    }
  })
})

</script>

<style scoped>
/* ============================================================
   学生端闯关页样式：深色霓虹 + 玻璃拟态 + 闯关路径
   所有颜色都先取学科包主题变量（--meta-*），取不到时用默认值，
   这样老师改主题色时整页跟着变。
   ============================================================ */
.pack-play {
  /* P0-7 别名化：局部变量全部指向全局主题 token（书页/西游主题差异由主题层变量覆写） */
  --pp-bg: var(--paper-200);
  --pp-cyan: var(--brand);
  --pp-gold: var(--warn);
  --pp-green: var(--ok);
  --pp-violet: var(--brand-deep);
  --pp-text: var(--ink-900);
  --pp-dim: var(--ink-400);
  --pp-line: var(--paper-400);
  --pp-panel: var(--paper-50);
  --pp-shadow: var(--shadow-1);

  position: relative;
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  /* 纸不需要光斑：底色就是纸 */
  background: var(--paper-200);
  color: var(--pp-text);
  font-family: var(--font-sans);
}

/* 背景光斑：只做氛围，不参与交互（书页主题下整层已被主题层 display:none 隐藏） */
.pp-aurora { position: fixed; inset: 0; pointer-events: none; z-index: 0; overflow: hidden; }
.pp-aurora span {
  position: absolute; display: block; border-radius: 50%; filter: blur(70px); opacity: 0.15;
  animation: pp-float 18s ease-in-out infinite;
}
.pp-aurora span:nth-child(1) { width: 420px; height: 420px; left: -120px; top: 8%; background: rgba(var(--ink-rgb), 0.05); }
.pp-aurora span:nth-child(2) { width: 360px; height: 360px; right: -100px; top: 26%; background: rgba(var(--brand-rgb), 0.05); animation-delay: -6s; }
.pp-aurora span:nth-child(3) { width: 320px; height: 320px; left: 38%; bottom: -140px; background: rgba(var(--seal-rgb), 0.04); animation-delay: -11s; }
@keyframes pp-float {
  0%, 100% { transform: translate3d(0, 0, 0) scale(1); }
  50% { transform: translate3d(28px, -26px, 0) scale(1.07); }
}

/* ---------------- 顶栏（形制 A：实底 + 双界栏由主题层下沉） ---------------- */
.pp-head {
  position: relative; z-index: 20; flex: 0 0 auto;
  display: flex; align-items: center; gap: 18px; flex-wrap: wrap;
  padding: 0 22px; min-height: 56px;
  background: var(--paper-50);
  border-bottom: 1px solid var(--pp-line);
}
.pp-brand { display: flex; align-items: center; gap: 12px; }
.pp-logo {
  width: 44px; height: 44px; display: grid; place-items: center; font-size: 22px;
  border-radius: var(--r-md);
  background: var(--paper-100);
  border: 1px solid var(--paper-400);
  box-shadow: var(--shadow-1);
}
.pp-title { font-size: 17px; font-weight: 700; letter-spacing: 0.5px; color: var(--ink-900); }
.pp-sub { font-size: 12px; color: var(--pp-dim); margin-top: 3px; }

.pp-hud { display: flex; align-items: center; gap: 10px; margin-left: auto; }
.pp-chip-stat {
  min-width: 66px; padding: 6px 12px; text-align: center;
  border-radius: var(--r-sm); border: 1px solid var(--pp-line);
  background: var(--paper-100);
}
.pp-chip-stat b {
  display: block; font-size: 18px; font-weight: 700; color: var(--pp-cyan);
  font-family: var(--font-serif); font-variant-numeric: tabular-nums;
}
.pp-chip-stat b i { font-style: normal; font-size: 12px; color: var(--pp-dim); }
.pp-chip-stat span { font-size: 11px; letter-spacing: 0.6px; color: var(--pp-dim); }

.pp-ring {
  width: 46px; height: 46px; border-radius: 50%; position: relative;
  display: grid; place-items: center;
  box-shadow: var(--shadow-1);
}
.pp-ring::after {
  content: ''; position: absolute; inset: 5px; border-radius: 50%;
  background: var(--paper-50); border: 1px solid var(--paper-400);
}
.pp-ring span { position: relative; z-index: 1; font-size: 12px; font-weight: 700; color: var(--pp-cyan); font-family: var(--font-serif); font-variant-numeric: tabular-nums; }

.pp-switch { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pp-switch-label { font-size: 12px; color: var(--pp-dim); }
.pp-select {
  padding: 7px 10px; border-radius: var(--r-sm); font-size: 13px;
  border: 1px solid var(--pp-line); background: var(--paper-50); color: var(--pp-text);
}
.pp-btn-ghost {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 7px 12px; border-radius: var(--r-sm); font-size: 13px; cursor: pointer;
  border: 1px solid var(--pp-line); background: transparent; color: var(--ink-500);
  text-decoration: none; transition: all 0.18s ease;
}
.pp-btn-ghost:hover { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); transform: none; }
.pp-btn-ghost:disabled { opacity: 0.5; cursor: not-allowed; }
.pp-btn {
  padding: 8px 14px; border-radius: var(--r-sm); cursor: pointer; font-size: 13px; font-weight: 600;
  border: 1px solid var(--paper-400);
  background: var(--paper-100);
  color: var(--ink-700);
}

.pp-error, .pp-loading {
  position: relative; z-index: 1; margin: 24px 22px; padding: 16px 18px; border-radius: var(--r-md);
  border: 1px solid var(--danger); background: var(--danger-soft);
  display: flex; align-items: center; gap: 14px;
}
.pp-loading { border-color: var(--pp-line); background: var(--pp-panel); color: var(--pp-dim); }

/* ---------------- 两栏骨架：整页锁一屏，两栏各自内部滚动 ---------------- */
/* 之前左栏把 5 关全铺开，整页被拉到两屏多；现在 .pack-play 高度就是 100vh，
   左栏只讲当前这一关，左右两栏各自滚动，页面本身永远不产生滚动条。 */
.pp-body {
  position: relative; z-index: 1; flex: 1; min-height: 0;
  display: grid; grid-template-columns: 300px minmax(0, 1fr);
  gap: 16px; align-items: stretch;
  padding: 14px 22px 16px;
  overflow: hidden;
}
.pp-side {
  min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding-right: 4px;
}

/* 返回：全页唯一的全局出口。做轻、收在侧栏顶，不跟任务卡抢视觉重心 */
.pp-back {
  display: inline-flex; align-items: center; gap: 6px;
  margin-bottom: 10px; padding: 6px 14px 6px 10px;
  border-radius: 999px;
  border: 1px solid var(--paper-400);
  background: var(--paper-50);
  color: var(--ink-500);
  font-size: 12.5px; font-family: inherit; cursor: pointer;
  transition: color 0.18s ease, border-color 0.18s ease, background 0.18s ease;
}
.pp-back:hover {
  color: var(--brand-deep); border-color: var(--brand); background: var(--brand-soft);
}
.pp-back-arrow { font-size: 14px; line-height: 1; }


/* ---------------- 总进度 ---------------- */
.pp-progress {
  padding: 12px 14px 14px; border-radius: var(--r-md); margin-bottom: 14px;
  border: 1px solid var(--pp-line); background: var(--pp-panel);
}
.pp-progress-top { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 9px; }
.pp-progress-title { font-size: 13px; font-weight: 700; letter-spacing: 0.4px; color: var(--pp-dim); }
.pp-progress-num { font-size: 13px; font-weight: 700; color: var(--pp-cyan); font-variant-numeric: tabular-nums; }
.pp-progress-bar { height: 8px; border-radius: var(--r-pill); background: var(--paper-300); overflow: hidden; }
.pp-progress-fill {
  height: 100%; border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--paper-500), var(--brand));
  box-shadow: none;
  transition: width 0.6s cubic-bezier(0.22, 1, 0.36, 1);
}
.pp-progress-text { margin-top: 8px; font-size: 12px; color: var(--pp-dim); }

/* ---------------- 关卡 ---------------- */
.pp-level {
  margin-bottom: 14px; padding: 12px 12px 8px; border-radius: var(--r-md);
  border: 1px solid var(--pp-line); background: var(--pp-panel);
  box-shadow: var(--pp-shadow);
}
.pp-level-head { display: grid; grid-template-columns: 42px 1fr auto; gap: 10px; align-items: center; }
.pp-level-badge {
  width: 42px; height: 42px; display: grid; place-items: center; border-radius: var(--r-md);
  font-size: 14px; font-weight: 700; color: var(--brand-deep);
  background: var(--brand-soft);
  box-shadow: var(--shadow-1);
}
.pp-level-info { min-width: 0; }
.pp-level-name { font-size: 14px; font-weight: 700; color: var(--ink-900); display: flex; align-items: center; gap: 6px; }
.pp-level-stars { color: var(--pp-gold); font-size: 12px; letter-spacing: 1px; }
.pp-level-goal {
  margin: 3px 0 0; font-size: 12px; line-height: 1.6; color: var(--pp-dim);
}
.pp-level-count {
  font-size: 12px; font-weight: 700; font-variant-numeric: tabular-nums;
  padding: 3px 9px; border-radius: var(--r-seal);
  border: 1px solid var(--paper-400); background: var(--paper-100); color: var(--pp-cyan);
}

/* 本关任务列表：只列这一关（紧凑成行），不再铺开 5 关的蛇形长链 */
.pp-path { list-style: none; margin: 10px 0 4px; padding: 0; }
.pp-path-item { position: relative; }
.pp-path-item + .pp-path-item::before {
  content: ''; position: absolute; left: 20px; top: -5px; width: 2px; height: 12px;
  background-image: repeating-linear-gradient(180deg, rgba(var(--brand-rgb), 0.5) 0 4px, transparent 4px 9px);
}
/* 上一个节点已通关：连线变金色，一眼看出"我走到哪了" */
.pp-path-item[data-state='done'] + .pp-path-item::before {
  background-image: repeating-linear-gradient(180deg, rgba(var(--warn-rgb), 0.75) 0 4px, transparent 4px 9px);
}

/* ---------------- 本班投放策略 ---------------- */

.pp-lockhint {
  margin: -4px 0 8px; padding: 6px 10px; border-radius: var(--r-sm);
  background: var(--warn-soft); color: var(--warn); font-size: 11.5px;
}

/* ---------------- 关卡切换芯片（L1..L5） ---------------- */
.pp-levels { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.pp-level-chip {
  flex: 1 1 52px; min-width: 52px; padding: 6px 4px; border-radius: var(--r-sm); cursor: pointer;
  display: flex; flex-direction: column; align-items: center; gap: 1px;
  border: 1px solid var(--pp-line); background: var(--pp-panel); color: var(--pp-text);
  transition: all 0.18s ease;
}
.pp-level-chip b { font-size: 13px; font-weight: 700; font-family: var(--font-serif); }
.pp-level-chip span { font-size: 12px; color: var(--pp-dim); font-variant-numeric: tabular-nums; }
.pp-level-chip:hover { border-color: var(--brand); transform: none; }
.pp-level-chip.on {
  border-color: var(--brand);
  background: var(--brand-soft);
}
.pp-level-chip.on b { color: var(--brand-deep); }
.pp-level-chip.all span { color: var(--ok); font-weight: 700; }
/* 未通过提示态：作答完了但总分没到及格线，用警示色 token 区别于「全过」的绿色 */
.pp-level-chip.failed { border-color: rgba(var(--warn-rgb), 0.55); background: var(--warn-soft); }
.pp-level-chip.failed span { color: var(--warn); font-weight: 700; }
.pp-level-chip.locked { opacity: 0.55; border-style: dashed; }
.pp-level-chip.locked b { font-size: 12px; }
.pp-level-chip.locked:hover { border-color: var(--pp-line); }

/* ---------------- 本关内的分组小标题 ---------------- */
.pp-level-sec {
  display: flex; align-items: baseline; justify-content: space-between;
  margin: 12px 0 2px; padding-top: 10px; border-top: 1px dashed var(--pp-line);
}
.pp-level-sec-label { font-size: 12px; font-weight: 750; letter-spacing: 0.5px; color: var(--pp-dim); }
.pp-level-sec-num { font-size: 12px; color: var(--pp-cyan); font-variant-numeric: tabular-nums; }

/* 本关能提升的能力（权重来自学科包 task_ability，非学科写死） */
.pp-level-ability { margin-top: 12px; }
.pp-ability-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 7px; }
.pp-ability-item {
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  padding: 5px 9px; border-radius: 10px; font-size: 12px; min-width: 0;
  border: 1px solid rgba(var(--brand-rgb), 0.2); background: rgba(var(--brand-rgb), 0.06);
}
.pp-ability-item b {
  font-weight: 650; color: var(--pp-text); min-width: 0;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.pp-ability-item i { font-style: normal; color: var(--pp-cyan); font-variant-numeric: tabular-nums; flex: 0 0 auto; }

.pp-task {
  display: flex; align-items: center; gap: 11px; width: 100%;
  margin: 3px 0; padding: 8px 10px; border-radius: var(--r-sm);
  border: 1px solid transparent; background: transparent;
  color: inherit; text-align: left; cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
/* 悬停底色必须是**实色浅色**：书页上用极淡赭色，不抹掉行的浅底 */
.pp-task:hover { background: rgba(var(--brand-rgb), 0.05); border-color: var(--brand); transform: none; }
.pp-task:hover .pp-node { transform: none; }
/* 还没开始的任务：整体压暗降饱和，但不禁用（平台不做硬性锁定，允许跳关） */
.pp-task[data-state='todo'] { filter: saturate(0.6) brightness(0.82); }
.pp-task[data-state='todo']:hover { filter: none; }
.pp-task.active {
  background: var(--brand-soft);
  border-color: var(--brand);
  box-shadow: inset 3px 0 0 var(--brand);
}
/* 任务圆点：圆形 → 小方印（书页签名） */
.pp-node {
  flex: 0 0 auto; width: 38px; height: 38px; border-radius: var(--r-seal);
  display: grid; place-items: center; font-size: 14px; font-weight: 700; font-family: var(--font-serif);
  border: 1px solid var(--paper-400); background: var(--paper-50);
  color: var(--ink-500); transition: background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
}
.pp-task[data-state='done'] .pp-node {
  border-color: var(--ok); color: var(--ok);
  background: var(--ok-soft);
  box-shadow: none;
}
.pp-task[data-state='current'] .pp-node {
  position: relative;
  border-color: var(--seal);
  background: var(--paper-50);
  color: var(--seal);
  box-shadow: var(--ring-seal);
}
.pp-task[data-state='current'] .pp-node::after {
  content: ''; width: 8px; height: 8px; border-radius: 50%; background: var(--seal);
}
/* 当前节点的呼吸环：只动 opacity，不 scale（书页纪律） */
.pp-task[data-state='current'] .pp-node::before {
  content: ''; position: absolute; inset: -7px; border-radius: var(--r-seal);
  border: 2px solid rgba(var(--seal-rgb), 0.4);
  animation: pp-breath 2.4s ease-in-out infinite;
}
@keyframes pp-breath {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 0.8; }
}
.pp-node-body { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.pp-task-name {
  font-size: 13px; font-weight: 600; color: var(--pp-text);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.pp-node-meta { display: flex; align-items: center; gap: 6px; }
.pp-task-id { font-size: 12px; color: var(--pp-dim); font-variant-numeric: tabular-nums; letter-spacing: 0.3px; }
.pp-now {
  font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--seal); color: var(--paper-50); border: 1px solid var(--seal);
}
.pp-done-tag {
  font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--ok-soft); color: var(--ok); border: 1px solid var(--ok);
}
/* 前置未掌握：路径上给个虚线提醒，但**不阻止**点进去 */
.pp-blocked-tag {
  font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--warn-soft); color: var(--warn); border: 1px dashed var(--warn);
}
.pp-path-item[data-blocked='1'] .pp-task { border-style: dashed; }
.pp-task.locked { opacity: 0.55; cursor: not-allowed; }
.pp-task.locked .pp-task-name { text-decoration: line-through; }


.pp-empty-rec { margin: 10px 0 0; font-size: 13px; line-height: 1.75; color: var(--pp-text); max-width: 62ch; }
.pp-empty-rec b { color: var(--pp-cyan); }
.pp-empty-go {
  margin-top: 12px; padding: 8px 18px; border-radius: var(--r-sm); cursor: pointer;
  font-size: 13px; font-weight: 600; letter-spacing: 0.5px; color: var(--paper-50); border: 1px solid var(--seal);
  background: var(--seal);
}
.pp-empty-go:hover { background: var(--seal-deep); border-color: var(--seal-deep); }

/* ---------------- 右侧作答区 ---------------- */
.pp-main {
  min-width: 0; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding-right: 4px;
  display: flex; flex-direction: column; gap: 14px;
}
.pp-glass {
  border-radius: var(--r-md); border: 1px solid var(--pp-line);
  background: var(--pp-panel);
  box-shadow: var(--pp-shadow);
}
.pp-task-head { display: flex; gap: 16px; align-items: flex-start; padding: 15px 18px; }
.pp-task-titlewrap { min-width: 0; flex: 1; }
.pp-task-topline { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.pp-task-id {
  font-size: 12px; font-weight: 700; letter-spacing: 0.4px; font-variant-numeric: tabular-nums;
  padding: 2px 8px; border-radius: var(--r-seal); background: var(--paper-100);
  border: 1px solid var(--paper-400); color: var(--pp-cyan);
}
.pp-task-level { font-size: 12px; color: var(--pp-dim); }
.pp-task-title { margin: 0; font-size: 20px; font-weight: 700; color: var(--ink-900); letter-spacing: 0.2px; }
.pp-task-desc {
  margin: 8px 0 0; font-size: 13px; line-height: 1.75; color: var(--pp-dim); max-width: 84ch;
  /* 说明再长也只占 3 行，别让任务头卡把作答区挤下去 */
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

.pp-task-meta { display: flex; flex-direction: column; align-items: flex-end; gap: 8px; flex: 0 0 auto; }
.pp-badge {
  font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: var(--r-seal); white-space: nowrap;
  /* 「已通关 · N 分」里 FxNumber 滚动时非等宽数字会抖 badge 宽度 */
  font-variant-numeric: tabular-nums;
}
.pp-badge.ok { background: var(--ok-soft); color: var(--ok); border: 1px solid var(--ok); }
.pp-badge.warn { background: var(--warn-soft); color: var(--warn); border: 1px solid var(--warn); }
.pp-task-reward { font-size: 12px; color: var(--pp-dim); white-space: nowrap; }
/* 知识图谱入口：任务卡右上角（状态徽章/积分之下），数字 = 本任务覆盖的知识点数 */
.pp-kg-btn {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 5px 12px; border-radius: var(--r-sm);
  border: 1px solid var(--paper-400); background: var(--paper-50);
  color: var(--brand); font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
  transition: background var(--dur-2) var(--ease-out), border-color var(--dur-2) var(--ease-out), box-shadow var(--dur-2) var(--ease-out);
}
.pp-kg-btn:hover { border-color: var(--brand); background: var(--brand-soft); box-shadow: var(--shadow-2); }
.pp-kg-btn:active { transform: translateY(1px); }
.pp-kg-btn em {
  font-style: normal; min-width: 17px; height: 17px; padding: 0 4px;
  border-radius: var(--r-seal); background: var(--seal); color: var(--paper-50);
  font-size: 10.5px; font-weight: 700; display: grid; place-items: center; font-family: var(--font-serif);
}

/* 老师就地编辑：默认不可见，hover 才提示 */
.pp-editable { cursor: text; border-radius: 3px; transition: background 0.15s; }
.pp-editable:hover { background: rgba(var(--brand-rgb), 0.08); box-shadow: 0 0 0 3px rgba(var(--brand-rgb), 0.08); }
.pp-edit-input {
  width: 100%; border: 1px solid var(--paper-500); border-radius: var(--r-sm);
  padding: 6px 10px; font-family: inherit; color: var(--ink-900);
  background: var(--paper-50); outline: none;
}
/* 与 .pp-task-title(20px) 同字号：教师点标题进入编辑态时不再跳变 */
.pp-edit-title { font-size: 20px; font-weight: 700; line-height: 1.3; }
.pp-edit-desc { font-size: 13px; line-height: 1.6; resize: vertical; margin-top: 6px; }

/* 阶段 stepper */
.pp-stages { display: flex; flex-wrap: wrap; gap: 8px; }
.pp-stage-tab {
  display: flex; align-items: center; gap: 9px; padding: 8px 14px 8px 9px;
  border-radius: 0; cursor: pointer; font-size: 13px;
  border: none; border-bottom: 2px solid transparent; background: transparent; color: var(--pp-dim);
  transition: all 0.18s ease;
}
.pp-stage-tab:hover { border-color: transparent; background: rgba(var(--brand-rgb), 0.05); transform: none; color: var(--pp-cyan); }
.pp-stage-tab.active {
  color: var(--pp-cyan); font-weight: 700;
  box-shadow: inset 0 -2px 0 var(--brand); background: transparent;
}
.pp-stage-dot {
  width: 20px; height: 20px; border-radius: 50%; display: grid; place-items: center;
  font-size: 11px; font-weight: 600; font-family: var(--font-sans);
  border: 1px solid var(--paper-400); background: var(--paper-100); color: var(--ink-400);
  transition: background var(--dur-1) var(--ease-std), border-color var(--dur-1) var(--ease-std);
}
.pp-stage-tab.done .pp-stage-dot {
  border-color: transparent; color: var(--seal-deep);
  background: var(--ok-soft);
}
.pp-stage-tab.active .pp-stage-dot {
  border-color: var(--brand); background: var(--brand); color: #fff;
}
.pp-stage-score { font-size: 12px; font-weight: 700; color: var(--pp-green); font-variant-numeric: tabular-nums; font-family: var(--font-serif); }

.pp-items { display: flex; flex-direction: column; gap: 12px; }

/* 结算面板 */
.pp-result {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto;
  gap: 16px; align-items: center;
  padding: 16px 18px; border-radius: var(--r-md);
  animation: pp-rise 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.pp-result.ok { border: 1px solid var(--ok); background: var(--ok-soft); box-shadow: inset 3px 0 0 var(--ok); }
.pp-result.warn { border: 1px solid var(--warn); background: var(--warn-soft); box-shadow: inset 3px 0 0 var(--warn); }
@keyframes pp-rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
.pp-result-stars { display: flex; gap: 2px; }
.pp-result-stars span {
  font-size: 22px; color: var(--pp-gold); text-shadow: 0 0 14px rgba(var(--pp-gold-rgb, 245, 158, 11), 0.55);
  animation: pp-star-pop 0.5s cubic-bezier(0.34, 1.56, 0.64, 1) both;
}
.pp-result-stars span.dim { color: rgba(var(--ink-rgb), 0.16); text-shadow: none; }
@keyframes pp-star-pop { from { opacity: 0; transform: scale(0.3) rotate(-25deg); } to { opacity: 1; transform: none; } }
.pp-chip-todo {
  color: var(--warn);
  border-color: rgba(var(--warn-rgb), 0.45);
  background: var(--warn-soft);
}
.pp-cta-ghost {
  background: transparent;
  color: inherit;
  border: 1px solid currentColor;
  opacity: 0.85;
}
.pp-result-title { font-size: 15px; font-weight: 700; color: var(--ink-900); }
.pp-result-detail { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.pp-chip {
  font-size: 12px; padding: 3px 8px; border-radius: var(--r-seal); font-variant-numeric: tabular-nums;
  border: 1px solid var(--pp-line); color: var(--pp-dim);
}
.pp-chip.ok { border-color: rgba(var(--ok-rgb), 0.45); color: var(--ok); background: var(--ok-soft); }
.pp-chip.bad { border-color: rgba(var(--danger-rgb), 0.45); color: var(--danger); background: var(--danger-soft); }
.pp-result-score { text-align: center; }
.pp-result-score b { display: block; font-size: 30px; font-weight: 700; color: var(--pp-cyan); font-variant-numeric: tabular-nums; line-height: 1; font-family: var(--font-serif); }
.pp-result-score small { font-size: 12px; color: var(--pp-dim); }
.pp-graph-link {
  width: 100%; margin-top: 12px; padding: 9px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-100);
  color: var(--pp-text); font-size: 13px; font-weight: 600; letter-spacing: 0.2px;
  transition: background 0.18s ease, border-color 0.18s ease;
}
.pp-graph-link:hover { transform: none; background: var(--brand-soft); border-color: var(--brand); }
.pp-cta {
  position: relative; overflow: hidden; cursor: pointer; white-space: nowrap;
  padding: 11px 18px; border-radius: var(--r-sm); font-size: 13px; font-weight: 600;
  border: 1px solid var(--seal); color: var(--paper-50);
  background: var(--seal);
  box-shadow: none;
}
.pp-cta:hover { background: var(--seal-deep); border-color: var(--seal-deep); }
.pp-cta::after { content: none; }

.pp-empty { padding: 22px; text-align: center; color: var(--pp-dim); font-size: 13px; }
.pp-closed.pp-closed {
  flex: 1 1 auto; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 4px;
}
.pp-closed.pp-closed p { margin: 0; font-size: 14px; color: var(--pp-text); }
.pp-closed .pp-empty-hint { font-size: 12px; color: var(--pp-dim); }
.pp-empty-icon { font-size: 30px; margin-bottom: 8px; }
.pp-empty-hint { font-size: 12px; line-height: 1.8; color: var(--pp-dim); max-width: 60ch; margin: 10px auto 0; }
.pp-empty-hint code { color: var(--pp-cyan); font-size: 12px; }

/* ---------------- 通关彩带 ---------------- */
.pp-confetti { position: fixed; inset: 0; pointer-events: none; z-index: 60; overflow: hidden; }
.pp-confetti span {
  position: absolute; top: -14px; width: 8px; height: 13px; border-radius: 2px; opacity: 0.95;
  animation-name: pp-confetti-fall; animation-timing-function: cubic-bezier(0.3, 0.7, 0.5, 1);
  animation-fill-mode: forwards;
}
@keyframes pp-confetti-fall {
  0% { transform: translate3d(0, 0, 0) rotate(0deg); opacity: 1; }
  100% { transform: translate3d(var(--drift, 0px), 105vh, 0) rotate(540deg); opacity: 0.9; }
}

/* 知识图谱入口（任务头右侧） */
.pp-graph-btn {
  font-size: 12px; padding: 3px 10px; border-radius: var(--r-seal); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-100); color: var(--pp-cyan);
  transition: background 0.16s ease;
}
.pp-graph-btn:hover { background: var(--brand-soft); transform: none; }
/* ---- 阶段完成卡：庆祝徽章 + 大号得分重心 + 指标小卡 + 主次分层的按钮 ---- */
.pp-done-card { width: min(420px, 94vw); padding: 30px 26px 22px; gap: 0; }
.pp-done-badge {
  width: 64px; height: 64px; margin: 0 auto 10px; color: var(--seal);
  animation: pp-done-pop 0.45s cubic-bezier(0.34, 1.56, 0.64, 1) both;
}
.pp-done-badge svg { display: block; width: 100%; height: 100%; }
.pp-done-badge .pp-done-check {
  stroke-dasharray: 34; stroke-dashoffset: 34;
  animation: pp-done-draw 0.4s ease-out 0.2s forwards;
}
.pp-done-badge .pp-done-spark line {
  stroke: var(--warn); stroke-width: 3; stroke-linecap: round; opacity: 0;
  animation: pp-done-spark 0.55s ease-out 0.3s forwards;
}
.pp-done-badge .pp-done-spark line:nth-child(2) { animation-delay: 0.38s; }
.pp-done-badge .pp-done-spark line:nth-child(3) { animation-delay: 0.36s; }
.pp-done-badge .pp-done-spark line:nth-child(4) { animation-delay: 0.44s; }
.pp-done-badge .pp-done-spark line:nth-child(5) { animation-delay: 0.42s; }
@keyframes pp-done-pop {
  from { opacity: 0; transform: scale(0.4) rotate(-12deg); }
  to { opacity: 1; transform: none; }
}
@keyframes pp-done-draw { to { stroke-dashoffset: 0; } }
@keyframes pp-done-spark { to { opacity: 0.95; } }
.pp-done-head { text-align: center; }
.pp-done-card .pp-guide-title { font-size: 21px; letter-spacing: 0.4px; }
.pp-done-sub { margin: 6px 0 0; font-size: 12px; line-height: 1.6; color: var(--ink-500); }
/* 大号得分：整卡唯一视觉重心，行间虚线把视线聚到数字上 */
.pp-done-score {
  display: flex; align-items: baseline; justify-content: center; gap: 6px;
  margin: 14px 0 12px; padding: 14px 0;
  border-top: 1px dashed var(--paper-300); border-bottom: 1px dashed var(--paper-300);
  animation: pp-done-rise 0.4s cubic-bezier(0.22, 1, 0.36, 1) 0.1s backwards;
}
.pp-done-num {
  font-family: var(--font-serif); font-size: 52px; font-weight: 700; line-height: 1;
  color: var(--seal); font-variant-numeric: tabular-nums;
}
.pp-done-unit { font-size: 14px; font-weight: 700; color: var(--seal); }
.pp-done-label { font-size: 11px; color: var(--ink-500); }
/* 指标小卡：用时 / 答对 / 错误，通关时追加任务总分 */
.pp-done-facts {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px;
  animation: pp-done-rise 0.4s cubic-bezier(0.22, 1, 0.36, 1) 0.18s backwards;
}
.pp-done-facts:has(.pp-done-fact:nth-child(4)) { grid-template-columns: repeat(4, 1fr); }
.pp-done-fact {
  display: flex; flex-direction: column; align-items: center; gap: 3px;
  padding: 9px 4px; border-radius: var(--r-sm);
  background: var(--paper-100); border: 1px solid var(--paper-400);
}
.pp-done-fact b { font-size: 14px; font-weight: 700; color: var(--ink-700); font-variant-numeric: tabular-nums; }
/* 10.5px 配 ink-400（duo 下 #afafaf）太浅，结算弹窗的指标标签加深一档 */
.pp-done-fact span { font-size: 10.5px; color: var(--ink-500); }
.pp-done-actions {
  display: flex; flex-direction: column; gap: 9px; margin-top: 14px;
  animation: pp-done-rise 0.4s cubic-bezier(0.22, 1, 0.36, 1) 0.26s backwards;
}
.pp-done-primary { margin-top: 0; width: 100%; white-space: nowrap; padding: 13px 0; font-size: 15px; }
.pp-done-links { display: flex; gap: 8px; }
.pp-done-links .pp-guide-chip { flex: 1 1 0; text-align: center; padding: 8px 4px; white-space: nowrap; }
@keyframes pp-done-rise {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: none; }
}
/* 左栏：AI 闯关报告（每个子任务一行 + 关卡总结） */
.pp-report-block { margin-top: 14px; }
.pp-report-head {
  font-size: 12px; font-weight: 700; letter-spacing: 0.5px; color: var(--pp-dim);
  margin-bottom: 7px;
}
.pp-report-row {
  display: flex; align-items: center; gap: 7px; width: 100%; text-align: left;
  padding: 5px 9px; margin-bottom: 5px; border-radius: var(--r-sm); cursor: not-allowed;
  border: 1px solid var(--paper-400); background: var(--paper-100);
  color: var(--pp-dim); font-size: 12px; transition: all 0.16s ease;
}
.pp-report-row.ok {
  cursor: pointer; color: var(--pp-text);
  border-color: var(--brand); background: var(--brand-soft);
}
.pp-report-row.ok:hover { background: rgba(var(--brand-rgb), 0.14); transform: none; }
.pp-rr-id { flex: 0 0 auto; font-weight: 700; color: var(--pp-cyan); font-family: var(--font-serif); }
.pp-rr-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pp-rr-tag {
  flex: 0 0 auto; font-size: 12px; padding: 1px 7px; border-radius: var(--r-seal);
  border: 1px solid var(--paper-400); color: var(--pp-cyan); background: var(--paper-50);
}
.pp-rr-mark { flex: 0 0 auto; width: 12px; text-align: center; color: var(--ok); font-weight: 700; }
.pp-report-row:not(.ok) .pp-rr-mark { color: var(--ink-300); font-weight: 400; }
.pp-rr-level { margin-top: 2px; }
.pp-rr-level .pp-rr-name { font-weight: 700; }

/* 报告里的三个指标 */
.pp-metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 12px 0 6px; }
.pp-metric {
  text-align: center; padding: 10px 4px; border-radius: var(--r-sm);
  border: 1px solid var(--pp-line); background: var(--paper-100);
}
.pp-metric b { display: block; font-size: 18px; font-weight: 700; color: var(--pp-text); font-variant-numeric: tabular-nums; font-family: var(--font-serif); }
.pp-metric span { font-size: 12px; color: var(--pp-dim); }
.pp-metric.hi { border-color: var(--seal); background: rgba(var(--seal-rgb), 0.06); }
.pp-metric.hi b { color: var(--seal); }

/* 整关报告里的逐任务明细 */
.pp-lt-list { margin-top: 8px; }
.pp-lt-row {
  display: flex; align-items: baseline; gap: 8px; padding: 5px 0;
  border-bottom: 1px dashed var(--pp-line); font-size: 12px;
}
.pp-lt-row:last-child { border-bottom: 0; }
.pp-lt-name { color: var(--pp-text); }
.pp-lt-meta { margin-left: auto; font-size: 12px; color: var(--pp-dim); }
.pp-lt-score { color: var(--pp-cyan); font-weight: 700; min-width: 26px; text-align: right; font-family: var(--font-serif); }

.pp-report-card { width: min(560px, 94vw); }
.pp-report-meta { margin: 0; text-align: center; font-size: 12px; color: var(--pp-dim); font-variant-numeric: tabular-nums; }
.pp-report-busy { font-size: 13px; color: var(--pp-dim); }
.pp-report-body {
  margin: 0; max-height: 46vh; overflow: auto; white-space: pre-wrap;
  font-size: 13px; line-height: 1.8; color: var(--ink-700);
  padding: 12px 14px; border-radius: var(--r-sm); background: var(--paper-100); border: 1px solid var(--paper-400);
  font-family: inherit;
}
.pp-report-actions { display: flex; gap: 8px; align-items: center; }
.pp-report-actions .pp-guide-go { flex: 1; }

/* 关卡指引弹窗（模态规范：纸底 + 双界栏 + --shadow-modal，由主题层兜底） */
.pp-guide { position: fixed; inset: 0; z-index: 75; display: grid; place-items: center; padding: 24px; }
.pp-guide-mask { position: absolute; inset: 0; background: rgba(var(--ink-rgb), 0.4); backdrop-filter: blur(3px); }
.pp-guide-card {
  position: relative; width: min(460px, 94vw); padding: 26px 28px 22px;
  border-radius: var(--r-lg); background: var(--paper-50); border: 1px solid var(--paper-400);
  box-shadow: var(--shadow-modal);
  display: flex; flex-direction: column; gap: 14px;
  animation: ppGuideIn 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
@keyframes ppGuideIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.pp-guide-icon { font-size: 34px; text-align: center; line-height: 1; }
.pp-guide-title { margin: 0; text-align: center; font-size: 18px; font-weight: 700; color: var(--ink-900); }
.pp-guide-block { display: flex; flex-direction: column; gap: 6px; }
.pp-guide-label { font-size: 12px; font-weight: 700; letter-spacing: 0.5px; color: var(--pp-cyan); }
.pp-guide-text { margin: 0; font-size: 13px; line-height: 1.7; color: var(--ink-700); }
.pp-guide-chips { display: flex; flex-wrap: wrap; gap: 7px; }
.pp-guide-chip {
  font-size: 12px; padding: 5px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-100); color: var(--ink-700);
}
.pp-guide-chip:hover { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); }
.pp-guide-go {
  margin-top: 4px; padding: 11px 0; border: 1px solid var(--seal); border-radius: var(--r-sm); cursor: pointer;
  font-size: 14px; font-weight: 600; color: var(--paper-50);
  font-family: var(--font-serif); letter-spacing: 1.4px;
  background: var(--seal);
}
.pp-guide-go:hover:not(:disabled) { background: var(--seal-deep); border-color: var(--seal-deep); }
.pp-guide-go:active:not(:disabled) { box-shadow: inset 0 1px 2px rgba(var(--seal-rgb), 0.35); }


/* ---------------- 左栏：关卡介绍 / AI助学 两页签（书签式下划线，主题层兜底） ---------------- */
.pp-tabs { display: flex; gap: 8px; margin-bottom: 12px; }
.pp-tab {
  flex: 1 1 0; padding: 8px 10px; border-radius: 0; cursor: pointer; font-size: 13px;
  border: none; border-bottom: 2px solid transparent; background: transparent; color: var(--pp-dim);
  transition: all 0.18s ease;
}
.pp-tab:hover { border-color: transparent; color: var(--pp-cyan); }
.pp-tab.on {
  color: var(--pp-cyan); font-weight: 700;
  border-bottom-color: var(--brand); background: transparent;
}
.pp-ai { min-height: 0; }
.pp-ai-empty { font-size: 12px; color: var(--pp-dim); }

.pp-level-title {
  display: flex; align-items: center; gap: 8px; margin: 0 0 12px;
  font-size: 15px; font-weight: 700; color: var(--ink-900);
}
.pp-level-title .pp-level-count { margin-left: auto; }

.pp-block { margin-bottom: 14px; }
.pp-block-label {
  display: flex; align-items: baseline; gap: 8px; margin-bottom: 7px;
  font-size: 12px; font-weight: 700; letter-spacing: 0.5px; color: var(--pp-cyan);
}
.pp-block-label i { font-style: normal; font-weight: 400; font-size: 12px; color: var(--pp-cyan); }
.pp-block-text { margin: 0; font-size: 12px; line-height: 1.75; color: var(--pp-text); }

/* 任务行：id + 名称 + 状态标记（参考站「本关卡包含」的列表样式） */
.pp-path .pp-task {
  gap: 8px; margin: 3px 0; padding: 7px 9px; border-radius: var(--r-sm);
  border: 1px solid var(--pp-line); background: var(--paper-50);
}
.pp-path .pp-task:hover { transform: none; border-color: var(--brand); background: rgba(var(--brand-rgb), 0.05); }
.pp-path .pp-task .pp-task-id {
  flex: 0 0 auto; font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--paper-100); border: 1px solid var(--paper-400); color: var(--pp-cyan);
}
.pp-path .pp-task .pp-task-name { flex: 1 1 auto; min-width: 0; }
.pp-task-mark { flex: 0 0 auto; min-width: 26px; text-align: right; font-size: 12px; font-weight: 700; color: var(--pp-dim); }
.pp-task-mark[data-state='done'] { color: var(--ok); }
.pp-task-mark[data-blocked='1'] { color: var(--warn); }
.pp-task-mark[data-state='current'] {
  min-width: 0; font-size: 12px; font-weight: 700; color: var(--pp-cyan);
  padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--paper-100); border: 1px solid var(--brand);
}

/* 「本关卡能提升的赛证研岗匹配度」2×2 小卡 */
.pp-match-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.pp-match-card {
  min-width: 0; padding: 8px 9px; border-radius: var(--r-md);
  border: 1px solid var(--pp-line); border-left: 3px solid var(--m, var(--brand));
  background: var(--paper-50);
}
.pp-match-head {
  display: flex; align-items: center; gap: 5px; margin-bottom: 5px;
  font-size: 12px; font-weight: 700; color: var(--pp-text);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.pp-match-row { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 12px; }
.pp-match-row + .pp-match-row { margin-top: 3px; }
.pp-match-row span { min-width: 0; color: var(--pp-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pp-match-row b { margin-left: auto; flex: 0 0 auto; color: var(--m, var(--brand)); font-variant-numeric: tabular-nums; }

/* 阶段页签：整条通栏书签条 */
.pp-stages {
  flex-wrap: nowrap; gap: 0; overflow-x: auto; padding: 0;
  border: 1px solid var(--pp-line); border-radius: 0; background: var(--pp-panel);
}
.pp-stage-tab {
  flex: 1 1 0; min-width: 120px; justify-content: center; gap: 8px;
  padding: 11px 14px; border: 0; border-right: 1px solid var(--pp-line);
  border-radius: 0; background: transparent; font-size: 13px; color: var(--pp-dim);
}
.pp-stage-tab:last-child { border-right: 0; }
.pp-stage-tab:hover { transform: none; background: rgba(var(--brand-rgb), 0.05); }
.pp-stage-tab.active {
  color: var(--pp-cyan); font-weight: 700; border-radius: 0;
  background: transparent; box-shadow: inset 0 -2px 0 var(--brand);
}

/* 错题再练入口：贴在题目列表下方的一条提示带 */
.pp-practice {
  display: flex; align-items: center; gap: 12px;
  margin-top: 12px; padding: 10px 14px;
  border: 1px solid rgba(var(--warn-rgb), 0.35);
  background: var(--warn-soft);
  border-radius: var(--r-md);
}
.pp-practice-txt { font-size: 12.5px; color: var(--ink-700); }
.pp-practice-txt b { color: var(--warn); font-variant-numeric: tabular-nums; }
.pp-practice-go {
  margin-left: auto; flex: 0 0 auto;
  padding: 7px 16px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--brand); background: var(--brand); color: #fff;
  font-family: inherit; font-size: 13px; font-weight: 600;
  transition: background var(--dur-1) var(--ease-std);
}
.pp-practice-go:hover { background: var(--brand-deep); border-color: var(--brand-deep); }

/* 作答区是 flex 列：子元素不许被压缩，否则阶段页签（overflow-x:auto，
   自动最小高度为 0）会被挤成 2px，整条页签"消失" */
/* 错题再练入口：贴在题目列表下方的一条提示带 */
.pp-practice {
  display: flex; align-items: center; gap: 12px;
  margin-top: 12px; padding: 10px 14px;
  border: 1px solid rgba(var(--warn-rgb), 0.35);
  background: var(--warn-soft);
  border-radius: var(--r-md);
}
.pp-practice-txt { font-size: 12.5px; color: var(--ink-700); }
.pp-practice-txt b { color: var(--warn); font-variant-numeric: tabular-nums; }
.pp-practice-go {
  margin-left: auto; flex: 0 0 auto;
  padding: 7px 16px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--brand); background: var(--brand); color: #fff;
  font-family: inherit; font-size: 13px; font-weight: 600;
  transition: background var(--dur-1) var(--ease-std);
}
.pp-practice-go:hover { background: var(--brand-deep); border-color: var(--brand-deep); }

/* 次按钮：不计分的「同类再练」，视觉上必须弱于主按钮，否则学生分不清哪个才计分 */
.pp-practice-alt {
  flex: 0 0 auto; padding: 6px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: transparent; color: var(--ink-600);
  font-family: inherit; font-size: 12.5px;
}
.pp-practice-alt:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--paper-50); }

/* 变式题提示：贴在题目卡片上方，说明"为什么这道题跟上次不一样" */
/* 错题下方的"换个变式题重做"：纸质主题（duo/book 等）题区是浅玻璃底，
   原来的青底浅字（#7ee7f5 on rgba(8,145,178,.22)）在浅底上不可读，
   改走 brand 系（同 .pp-prereq-go 惯例）；深底 cosmos 在下方单独还原。
   （这里原本有两块一字不差的重复定义，已合并为一处。） */
.holo-q-retry {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  margin: 8px 0 2px; padding-top: 8px;
  border-top: 1px dashed rgba(148, 163, 184, 0.24);
}
.holo-q-retry-go {
  padding: 6px 14px; border-radius: var(--r-pill); cursor: pointer;
  border: 1px solid var(--brand);
  background: var(--brand-soft);
  color: var(--brand-deep); font: inherit; font-size: 12.5px; font-weight: 600;
  transition: background .16s ease, border-color .16s ease;
}
.holo-q-retry-go:hover { background: rgba(var(--brand-rgb), 0.2); }
.holo-q-retry-none { font-size: 11.5px; color: var(--ink-500); }
/* cosmos 题板是 #1e293b 深底：还原青底浅字 */
body[data-theme='cosmos'] .pack-play .holo-q-retry-go {
  border-color: rgba(34, 211, 238, 0.55);
  background: rgba(8, 145, 178, 0.22);
  color: #7ee7f5;
}
body[data-theme='cosmos'] .pack-play .holo-q-retry-go:hover { background: rgba(8, 145, 178, 0.36); border-color: rgba(34, 211, 238, 0.85); }
body[data-theme='cosmos'] .pack-play .holo-q-retry-none { color: rgba(203, 213, 225, 0.62); }

.pp-retry-note {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 8px; padding: 7px 11px;
  border: 1px solid var(--brand-soft); border-left: 3px solid var(--brand);
  border-radius: 0 var(--r-sm) var(--r-sm) 0;
  background: var(--brand-soft);
}
.pp-retry-tag {
  flex: 0 0 auto; padding: 1px 8px; border-radius: var(--r-seal);
  background: var(--brand); color: #fff; font-size: 11px; letter-spacing: 0.04em;
}
.pp-retry-txt { font-size: 12.5px; color: var(--ink-700); }

/* 已通过（上次用变式答对）：绿色系，和"变式题"那条区分开 */
.pp-passed-note {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 8px; padding: 7px 11px;
  border: 1px solid var(--ok-soft); border-left: 3px solid var(--ok);
  border-radius: 0 var(--r-sm) var(--r-sm) 0;
  background: var(--ok-soft);
}
.pp-passed-tag {
  flex: 0 0 auto; padding: 1px 8px; border-radius: var(--r-seal);
  background: var(--ok); color: #fff; font-size: 11px; letter-spacing: 0.04em;
}
.pp-passed-txt { font-size: 12.5px; color: var(--ink-700); }

/* 错题再练入口：贴在题目列表下方的一条提示带 */
.pp-practice {
  display: flex; align-items: center; gap: 12px;
  margin-top: 12px; padding: 10px 14px;
  border: 1px solid rgba(var(--warn-rgb), 0.35);
  background: var(--warn-soft);
  border-radius: var(--r-md);
}
.pp-practice-txt { font-size: 12.5px; color: var(--ink-700); }
.pp-practice-txt b { color: var(--warn); font-variant-numeric: tabular-nums; }
.pp-practice-go {
  margin-left: auto; flex: 0 0 auto;
  padding: 7px 16px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--brand); background: var(--brand); color: #fff;
  font-family: inherit; font-size: 13px; font-weight: 600;
  transition: background var(--dur-1) var(--ease-std);
}
.pp-practice-go:hover { background: var(--brand-deep); border-color: var(--brand-deep); }

.pp-main > * { flex: 0 0 auto; }

/* ---------------- 响应式 / 无障碍 ---------------- */
@media (max-width: 1080px) {
  /* 窄屏回到整页滚动，避免锁一屏后内容被压得没法看 */
  .pack-play { height: auto; min-height: 100vh; overflow: visible; }
  .pp-body { grid-template-columns: minmax(0, 1fr); overflow: visible; flex: none; }
  .pp-side, .pp-main { overflow: visible; }
  .pp-result { grid-template-columns: minmax(0, 1fr); justify-items: start; }
}
@media (prefers-reduced-motion: reduce) {
  .pp-aurora span, .pp-task[data-state='current'] .pp-node, .pp-result-stars span, .pp-confetti span {
    animation: none !important;
  }
  .pp-task:hover, .pp-stage-tab:hover, .pp-cta:hover::after { transform: none; }
}


/* ==========================================================================
   全息挑战视图 · 组件级复刻 open2_3d/ChallengeView.vue
   .holo-topbar / .tab-buttons / .task-item / .career-card /
   .stage-nav / .stage-header / .puzzle-area / .puzzle-bank / .stage-btn
   全部数据来自课程包；形制（圆角、彩条、进度条、胶囊、深色题区）在此统一。
   注意：theme-book.css 里有一组 .pack-play.theme-book.theme-book .pp-* 高优先级
   覆写（直角/下划线），所以这里的关键属性一律带 !important。
   ========================================================================== */
.pack-play {
  --holo-cyan: #0e7490;
  --holo-arena-bg: rgba(255, 255, 255, 0.82);
}

/* ---------- 顶栏：纸质主题仍用侧栏返回，cosmos 下 1:1 显示参考的 .holo-topbar ---------- */
.pack-play .holo-bar { display: none !important; }
body[data-theme='cosmos'] .pack-play .holo-bar {
  display: flex !important; align-items: center; justify-content: center;
  position: relative; flex: 0 0 auto; height: 34px; padding: 0 14px;
  background: linear-gradient(90deg, rgba(0, 150, 180, 0.12), rgba(0, 150, 180, 0.02)) !important;
  border-bottom: 1px solid rgba(0, 150, 180, 0.35);
  color: #0e7490; font-size: 16px; letter-spacing: 1px;
}
.pack-play .holo-bar-title {
  font-size: 18px; font-weight: 600; color: #0e7490;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 68vw;
}
.pack-play .holo-bar-actions { position: absolute; right: 14px; display: flex; gap: 8px; }
.pack-play .holo-bar-back, .pack-play .holo-bar-kg {
  padding: 3px 12px; border-radius: 6px; font-size: 11px; cursor: pointer; font-family: inherit;
}
.pack-play .holo-bar-back {
  background: rgba(0, 150, 180, 0.1); border: 1px solid rgba(0, 150, 180, 0.5); color: #0e7490;
}
.pack-play .holo-bar-kg {
  background: linear-gradient(135deg, #b08cff, #6a4dff);
  border: 1px solid rgba(160, 120, 255, 0.5); color: #fff;
}

/* ---------- 屏内骨架：参考 .holo-body 的 380px 左栏 + 12px 间距 ---------- */
.pack-play .pp-body {
  gap: 12px !important; padding: 12px !important;
  /* 左栏只放"这一关"的导航：300px 够放下关卡胶囊、任务名与匹配度条；
     原来的 360px 让作答区白白少 60px 宽（题板越窄越要多滚动）。 */
  grid-template-columns: 300px minmax(0, 1fr) !important;
}
.pack-play .pp-side { padding: 0 6px 0 0 !important; }
.pack-play .pp-main { gap: 8px !important; padding-right: 2px !important; }
body[data-theme='cosmos'] .pack-play .pp-back { display: none !important; }
body[data-theme='cosmos'] .pack-play .pp-aurora { display: none !important; }

/* ---------- 左栏页签：灰底胶囊 + 青色实心激活（参考 .tab-buttons） ---------- */
.pack-play .pp-tabs {
  gap: 4px !important; padding: 4px !important; margin-bottom: 10px !important;
  background: #cbd5e1 !important; border-radius: 10px !important;
}
.pack-play .pp-tab {
  flex: 1 1 0 !important; padding: 8px 4px !important;
  border: none !important; border-bottom: 0 !important; border-radius: 8px !important;
  background: transparent !important; color: #475569 !important;
  font-size: 12px !important; font-weight: 500 !important; letter-spacing: 1px;
  transition: all 0.25s;
}
.pack-play .pp-tab.on {
  color: #fff !important; font-weight: 600 !important; background: #0e7490 !important;
  box-shadow: 0 4px 14px rgba(14, 116, 144, 0.45) !important; transform: translateY(-2px) !important;
}
.pack-play .pp-levels { gap: 5px !important; margin-bottom: 10px !important; }
.pack-play .pp-level-chip {
  flex: 1 1 0 !important; padding: 4px 6px !important; border-radius: 8px !important;
  background: rgba(255, 255, 255, 0.75) !important; border: 1px solid rgba(0, 150, 180, 0.22) !important;
}
.pack-play .pp-level-chip.on { border-color: #00b8d4 !important; background: rgba(0, 184, 212, 0.14) !important; }
.pack-play .pp-level-chip.failed {
  border-color: rgba(245, 158, 11, 0.65) !important;
  background: rgba(245, 158, 11, 0.12) !important;
}
.pack-play .pp-level-chip.failed span { color: #b45309 !important; }
.pack-play .pp-level-title { font-size: 14px !important; color: #0e7490 !important; margin-bottom: 10px !important; }
.pack-play .pp-block { margin-bottom: 12px !important; }
.pack-play .pp-block-label {
  font-size: 10px !important; font-weight: 600 !important; letter-spacing: 2px !important;
  color: #475569 !important; margin-bottom: 6px !important;
}
.pack-play .pp-block-text { font-size: 12px !important; line-height: 1.7 !important; color: #2a6a7a !important; }

/* ---------- 任务行：参考 .task-item 的小圆角卡 + 当前项青底橙边 ---------- */
.pack-play .pp-path { margin: 0 !important; }
.pack-play .pp-path-item + .pp-path-item::before { display: none !important; }
.pack-play .pp-path .pp-task {
  display: flex !important; align-items: center !important; gap: 8px !important;
  margin: 4px 0 !important; padding: 6px 10px !important;
  border: 1px solid rgba(245, 158, 11, 0.55) !important; border-radius: 6px !important;
  background: #fff !important; font-size: 11px !important; box-shadow: none !important;
}
.pack-play .pp-path .pp-task.active {
  background: rgba(0, 184, 212, 0.12) !important; border-color: #00b8d4 !important;
  box-shadow: inset 3px 0 0 #f59e0b !important;
}
.pack-play .pp-path .pp-task.done { border-color: rgba(5, 150, 105, 0.5) !important; }
.pack-play .pp-path .pp-task .pp-task-name { color: #2a6a7a !important; }
.pack-play .pp-task-mark[data-state='current'] {
  border-radius: 999px !important; padding: 1px 8px !important;
  background: #0e7490 !important; color: #fff !important; border-color: #0e7490 !important;
}

/* ---------- 5C 四宫格：3px 彩顶条 + 两条细进度（参考 .career-card） ---------- */
.pack-play .pp-match-grid { gap: 8px !important; }
.pack-play .pp-match-card {
  position: relative; overflow: hidden; padding: 9px 9px 8px 11px !important;
  border: 1px solid rgba(0, 150, 180, 0.2) !important; border-left: 0 !important;
  border-radius: 8px !important; background: rgba(255, 255, 255, 0.88) !important;
}
.pack-play .pp-match-bar-top {
  position: absolute; left: 0; right: 0; top: 0; height: 3px; background: var(--m, #0891b2);
}
.pack-play .pp-match-head { font-size: 11px !important; color: #0f172a !important; gap: 5px !important; }
.pack-play .pp-match-emoji { font-size: 13px; }
.pack-play .pp-match-item { margin-top: 5px; }
.pack-play .pp-match-row { font-size: 10px !important; }
.pack-play .pp-match-row b { font-size: 10px !important; color: var(--m, #0891b2) !important; }
.pack-play .pp-match-bar {
  height: 2px; margin-top: 2px; border-radius: 999px;
  background: rgba(15, 23, 42, 0.08); overflow: hidden;
}
.pack-play .pp-match-bar i { display: block; height: 100%; border-radius: 999px; background: var(--m, #0891b2); }

/* ---------- AI 闯关报告：绿边圆角 + AI报告 胶囊（参考 .report-entry） ---------- */
.pack-play .pp-report-head {
  font-size: 10px !important; letter-spacing: 2px; color: #475569 !important;
  background: none !important; border: 0 !important; margin-bottom: 7px !important;
}
.pack-play .pp-report-row {
  gap: 8px !important; padding: 7px 10px !important; margin: 0 0 6px !important;
  border: 1px solid rgba(5, 150, 105, 0.45) !important; border-radius: 8px !important;
  background: rgba(5, 150, 105, 0.06) !important;
}
.pack-play .pp-report-row:not(.ok) {
  border-color: rgba(100, 116, 139, 0.28) !important;
  background: rgba(100, 116, 139, 0.05) !important; opacity: 0.75;
}
.pack-play .pp-rr-tag {
  font-size: 10px; padding: 1px 7px; border-radius: 5px;
  background: #059669; color: #fff; border: none;
}

/* ---------- 业务场景条 + 压成一条的任务头 ---------- */
.pack-play .holo-scene {
  display: flex; align-items: flex-start; gap: 8px; padding: 6px 10px;
  border-radius: 8px; border-left: 3px solid #0891b2;
  background: rgba(8, 145, 178, 0.09);
  font-size: 12px; line-height: 1.65; color: #0e7490;
}
.pack-play .holo-scene-tag { flex: 0 0 auto; font-weight: 700; color: #0891b2; }
.pack-play .holo-scene-text { flex: 1; min-width: 0; }
.pack-play .pp-task-head { align-items: center !important; gap: 12px !important; padding: 6px 12px !important; }
.pack-play .pp-task-topline { margin: 0 !important; }
.pack-play .pp-task-title { font-size: 15px !important; }
.pack-play .pp-task-desc { margin: 2px 0 0 !important; font-size: 11px !important; -webkit-line-clamp: 1 !important; }
.pack-play .pp-task-meta { flex-direction: row !important; align-items: center !important; gap: 8px !important; }
body[data-theme='cosmos'] .pack-play .pp-task-desc { display: none !important; }

/* ---------- 三阶段页签：通栏 + 状态圆点 + ★（参考 .stage-nav / .stage-tab） ---------- */
.pack-play .pp-stages.holo-stages {
  gap: 0 !important; flex-wrap: nowrap !important; overflow: hidden; padding: 0 !important;
  border: 1px solid rgba(0, 150, 180, 0.25) !important; border-radius: 8px !important;
  background: rgba(240, 248, 252, 0.9) !important;
}
.pack-play .holo-stages .pp-stage-tab {
  flex: 1 1 0 !important; min-width: 0 !important; justify-content: center !important;
  gap: 8px !important; padding: 7px 10px !important;
  border: 0 !important; border-right: 1px solid rgba(0, 150, 180, 0.18) !important;
  border-bottom: 2px solid transparent !important; border-radius: 0 !important;
  background: transparent !important; color: #475569 !important; font-size: 12px !important;
  box-shadow: none !important; transform: none !important;
}
.pack-play .holo-stages .pp-stage-tab:last-child { border-right: 0 !important; }
.pack-play .holo-stages .pp-stage-tab.active {
  color: #00b8d4 !important; background: rgba(0, 150, 180, 0.1) !important;
  border-bottom-color: #00b8d4 !important; box-shadow: none !important;
}
.pack-play .holo-stages .pp-stage-tab.placeholder { opacity: 0.55; cursor: default; }
.pack-play .pp-stage-dot { display: none !important; }
.pack-play .holo-stage-dot {
  width: 9px; height: 9px; border-radius: 50%; display: inline-block;
  background: #10b981; box-shadow: 0 0 6px rgba(16, 185, 129, 0.6);
}
.pack-play .holo-stage-dot.d1 { background: #f59e0b; box-shadow: 0 0 6px rgba(245, 158, 11, 0.6); }
.pack-play .holo-stage-dot.d2 { background: #ef4444; box-shadow: 0 0 6px rgba(239, 68, 68, 0.6); }
.pack-play .holo-stage-star { color: #f59e0b; font-size: 11px; }

/* ---------- 题目头（参考 .stage-header） ---------- */
.pack-play .holo-stage-head { display: flex; align-items: center; gap: 12px; padding: 0 4px; }
.pack-play .holo-stage-head-main { flex: 1; min-width: 0; }
.pack-play .holo-stage-title { margin: 0; font-size: 14px; font-weight: 600; color: #0e7490; }
.pack-play .holo-stage-desc { margin: 3px 0 0; font-size: 11px; color: #64748b; }
.pack-play .holo-kg-btn {
  flex: 0 0 auto; padding: 5px 14px; border-radius: 6px;
  border: 1px solid rgba(0, 150, 180, 0.4); background: rgba(255, 255, 255, 0.9);
  color: #0e7490; font-size: 12px; font-weight: 600; cursor: pointer; font-family: inherit;
}
.pack-play .holo-kg-btn:hover { background: rgba(0, 150, 180, 0.12); border-color: #00b8d4; }

/* ---------- 深色题区（参考 .puzzle-area 的代码板） ---------- */
.pack-play .holo-arena {
  display: flex; flex-direction: column;
  /* 按内容高度展开：一个阶段有多道题时整段连续排下来，滚动交给外层 .pp-main。
     写成 flex:1 1 auto 会让题区被压缩到容器高度，题多时直接溢出叠在一起
     （sx 主题没有 cosmos 那层 overflow:auto 兜底，表现就是"题叠题"）。 */
  flex: 0 0 auto !important;
  min-height: 170px; padding: 10px !important;
  border: 1px solid rgba(0, 150, 180, 0.2); border-radius: 10px !important;
  background: var(--holo-arena-bg);
}
/* 空题库没有内容可撑，仍占满可视区，避免只剩一条白带 */
.pack-play .pp-main > .holo-arena:has(.holo-arena-empty) {
  flex: 1 1 auto !important;
}
body[data-theme='cosmos'] .pack-play { --holo-arena-bg: #16202e; }
body[data-theme='cosmos'] .pack-play .holo-arena { border-color: rgba(0, 150, 180, 0.35) !important; }
.pack-play .holo-arena-top {
  display: flex; align-items: center; gap: 10px; margin-bottom: 8px;
  font-family: Consolas, 'Courier New', monospace; font-size: 10px; letter-spacing: 1px; color: #64748b;
}
body[data-theme='cosmos'] .pack-play .holo-arena-top { color: #7dd3fc; }
.pack-play .holo-arena-tag {
  padding: 2px 7px; border-radius: 5px;
  background: rgba(8, 145, 178, 0.14); color: #0e7490;
}
body[data-theme='cosmos'] .pack-play .holo-arena-tag { color: #7dd3fc; background: rgba(8, 145, 178, 0.24); }
.pack-play .holo-arena-line { flex: 1; height: 1px; background: rgba(0, 150, 180, 0.2); }
.pack-play .pp-items { gap: 10px !important; }
/* 题与题之间：一道虚分隔线 + 题号条，避免整段连续作答时"题叠题" */
.pack-play .holo-q + .holo-q {
  margin-top: 6px; padding-top: 14px;
  border-top: 1px dashed rgba(148, 163, 184, 0.28);
}
.pack-play .holo-q-head {
  display: flex; align-items: center; gap: 7px; margin-bottom: 7px;
}
.pack-play .holo-q-no {
  padding: 1px 8px; border-radius: var(--r-pill);
  border: 1px solid rgba(192, 138, 74, 0.5);
  background: rgba(192, 138, 74, 0.16);
  /* 题区在 duo/book 等纸质主题下是浅玻璃底，#d8b07a 浅金 11px 几乎不可读；
     改用项目黄铜色（= book --accent），深底 cosmos 在下方单独还原 */
  color: #9a6b22; font-size: 11px; font-weight: 700;
  font-variant-numeric: tabular-nums; letter-spacing: 0.2px;
}
.pack-play .holo-q-total { color: var(--ink-500); font-size: 10.5px; }
body[data-theme='cosmos'] .pack-play .holo-q-no { color: #d8b07a; }
body[data-theme='cosmos'] .pack-play .holo-q-total { color: rgba(203, 213, 225, 0.62); }
.pack-play .holo-q-rule { flex: 1; height: 1px; background: rgba(148, 163, 184, 0.22); }

/* 穿透子组件 scoped：深色区里的题干 / 填空 / 选项改成浅字 + 虚线空位 */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt) {
  color: #e2f0f6 !important;
  /* theme-modern.css 给 .qt 一张纯白卡（!important），深色题区里必须撤掉 */
  background: transparent !important;
  border: 1px solid rgba(125, 211, 252, 0.14) !important;
  border-radius: 8px !important;
  box-shadow: none !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.stage-runner) { color: #e2f0f6 !important; }
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-stem) {
  color: #bae6fd !important; font-family: Consolas, 'Courier New', monospace !important;
  font-size: 13px !important; line-height: 1.9 !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-title) { color: #67e8f9 !important; font-size: 13px !important; }
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-head) { color: #7dd3fc !important; }
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-input.blank) {
  min-width: 92px; text-align: center;
  background: rgba(255, 255, 255, 0.04) !important; color: #e0f2fe !important;
  border: 1px dashed rgba(125, 211, 252, 0.55) !important; border-radius: 6px !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option) {
  color: #cbd5e1 !important; border-bottom-color: rgba(125, 211, 252, 0.2) !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.selected) {
  background: rgba(8, 145, 178, 0.22) !important; color: #fff !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-points),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-badge) {
  color: #7dd3fc !important; border-color: rgba(125, 211, 252, 0.3) !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.sr-score) { color: #7dd3fc !important; }

/* ---------- 空题库：虚线空位骨架，不再是一条白条 + 大片空白 ---------- */
.pack-play .holo-arena-empty {
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 6px; padding: 12px; text-align: center;
}
.pack-play .holo-dashes { display: flex; gap: 10px; margin-bottom: 8px; }
.pack-play .holo-dashes span {
  width: 74px; height: 28px;
  border: 1px dashed rgba(15, 23, 42, 0.25); border-radius: 6px;
}
body[data-theme='cosmos'] .pack-play .holo-dashes span { border-color: rgba(125, 211, 252, 0.42); }
.pack-play .holo-arena-empty p { margin: 0; font-size: 13px; font-weight: 600; color: #475569; }
body[data-theme='cosmos'] .pack-play .holo-arena-empty p { color: #94a3b8; }
.pack-play .holo-arena-empty small { font-size: 11px; line-height: 1.6; max-width: 46ch; color: #64748b; }
.pack-play .holo-empty-go {
  margin-top: 6px; padding: 5px 14px; border-radius: 999px; cursor: pointer;
  border: 1px solid #0e7490; background: rgba(8, 145, 178, 0.1);
  color: #0e7490; font-size: 11px; font-family: inherit;
}


/* ---------- 底部青色条（参考 .stage-btn 全宽提交） ---------- */
.pack-play .holo-submit {
  position: sticky; bottom: 0; z-index: 5;
  display: flex; align-items: center; gap: 14px; padding: 7px 12px;
  border-radius: 8px; background: linear-gradient(135deg, #00b8d4, #0096b8); color: #fff;
  box-shadow: 0 4px 16px rgba(8, 145, 178, 0.28);
}
.pack-play .holo-submit-info { font-size: 12px; }
.pack-play .holo-submit-info b { font-variant-numeric: tabular-nums; }
.pack-play .holo-submit-btn {
  margin-left: auto; padding: 5px 18px; border-radius: 6px; cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.6); background: rgba(255, 255, 255, 0.16);
  color: #fff; font-size: 12px; font-weight: 600; font-family: inherit;
}
.pack-play .holo-submit-btn:hover { background: rgba(255, 255, 255, 0.28); }
.pack-play .holo-submit-btn:disabled { opacity: 0.55; cursor: not-allowed; }
/* 提交失败：整条变红，错误文案直接写在本条信息位里 */
.pack-play .holo-submit.err {
  background: linear-gradient(135deg, #dc2626, #b91c1c);
  box-shadow: 0 4px 16px rgba(220, 38, 38, 0.28);
}

/* ---------- 其余卡片统一圆角 ---------- */
.pack-play .pp-glass, .pack-play .pp-task-head { border-radius: 10px !important; }
.pack-play .pp-practice { border-radius: 8px !important; margin-top: 0 !important; }

@media (max-width: 1080px) {
  .pack-play .pp-body { grid-template-columns: minmax(0, 1fr) !important; }
  body[data-theme='cosmos'] .pack-play.theme-book.theme-book { height: auto !important; min-height: calc(100vh - 32px); }
}


/* --------------------------------------------------------------------------
   权重补丁：theme-modern.css 的
   body:is([data-theme=...]) .pack-play.theme-book.theme-book .pp-tab.on
   带 !important (0,6,1)，会把上面的青色实心胶囊压成淡蓝底。
   这里用 body[data-theme] + .theme-book.theme-book 提到更高权重。
   -------------------------------------------------------------------------- */
body[data-theme] .pack-play.theme-book.theme-book .pp-tabs {
  gap: 4px !important; padding: 4px !important;
  background: #cbd5e1 !important; border-radius: 10px !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-tab {
  flex: 1 1 0 !important; padding: 8px 4px !important;
  border: 0 !important; border-bottom: 0 !important; border-radius: 8px !important;
  background: transparent !important; color: #475569 !important;
  font-size: 12px !important; font-weight: 500 !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-tab.on {
  background: #0e7490 !important; color: #fff !important;
  box-shadow: 0 4px 14px rgba(14, 116, 144, 0.45) !important;
  transform: translateY(-2px) !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-tab:hover {
  background: rgba(255, 255, 255, 0.4) !important; color: #1e293b !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-tab.on:hover {
  background: #0e7490 !important; color: #fff !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-stages.holo-stages .pp-stage-tab {
  border-radius: 0 !important; border-bottom: 2px solid transparent !important;
  padding: 7px 10px !important; background: transparent !important; color: #475569 !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-stages.holo-stages .pp-stage-tab.active {
  background: rgba(0, 150, 180, 0.1) !important; color: #00b8d4 !important;
  border-bottom-color: #00b8d4 !important; box-shadow: none !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-stages.holo-stages .pp-stage-tab:hover {
  background: rgba(0, 150, 180, 0.06) !important; color: #0e7490 !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-match-card {
  border-radius: 8px !important; border-left: 0 !important;
  background: rgba(255, 255, 255, 0.88) !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-report-row {
  border-radius: 8px !important; background: rgba(5, 150, 105, 0.06) !important;
}
body[data-theme] .pack-play.theme-book.theme-book .pp-path .pp-task {
  border-radius: 6px !important; background: #fff !important;
}


/* 深色题区里的 StageRunner 自带一张白色玻璃卡（--meta-panel），
   浅色题干压在白底上等于看不见。这里把它换成深色玻璃，
   并把「提交本题」改回参考站的青色按钮。 */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.stage-runner) {
  gap: 8px !important; padding: 10px 12px !important;
  background: rgba(9, 18, 32, 0.55) !important;
  border: 1px solid rgba(125, 211, 252, 0.18) !important;
  border-radius: 8px !important;
  color: #e2f0f6 !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.sr-actions .qt-btn) {
  background: linear-gradient(135deg, #0891b2, #06b6d4) !important;
  color: #fff !important; border: none !important; border-radius: 6px !important;
  padding: 7px 20px !important; font-size: 12px !important; font-weight: 600 !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.sr-actions .qt-btn-ghost) {
  background: rgba(8, 145, 178, 0.12) !important; color: #7dd3fc !important;
  border: 1px solid rgba(125, 211, 252, 0.35) !important; border-radius: 6px !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-verdict) {
  color: #e2f0f6 !important; background: rgba(8, 145, 178, 0.12) !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-hint) {
  color: #94a3b8 !important;
}


/* ==========================================================================
   全息屏闯关页：比例与深色题区收口（仅 cosmos，纸质主题保持原样）
   参考 ChallengeView.vue：tab → 场景 → 题头 → 深色代码板 → 卡片库 → 提交条
   之前右栏叠了四层浅卡、题区 flex 无限撑高、青条 sticky 压住选项，
   且 theme-modern.css 给 .qt-option 的白底在深色板里变成四根白条。
   ========================================================================== */

/* ---------- 屏内比例 ---------- */
body[data-theme='cosmos'] .pack-play .pp-body {
  grid-template-columns: clamp(268px, 25vw, 310px) minmax(0, 1fr) !important;
  gap: 12px !important; padding: 10px 12px 12px !important;
}
body[data-theme='cosmos'] .pack-play .pp-main {
  overflow: hidden !important; gap: 8px !important; padding-right: 0 !important;
}
body[data-theme='cosmos'] .pack-play .pp-main > * { flex-shrink: 0 !important; }
body[data-theme='cosmos'] .pack-play .pp-main > .pp-task-head  { order: 0; }
body[data-theme='cosmos'] .pack-play .pp-main > .holo-stages   { order: 1; }
body[data-theme='cosmos'] .pack-play .pp-main > .holo-scene    { order: 2; }
body[data-theme='cosmos'] .pack-play .pp-main > .holo-stage-head { order: 3; }
body[data-theme='cosmos'] .pack-play .pp-main > .holo-arena    { order: 5; }
body[data-theme='cosmos'] .pack-play .pp-main > .pp-practice   { order: 6; }
body[data-theme='cosmos'] .pack-play .pp-main > .holo-submit   { order: 7; }

/* 任务头：压成一行面包屑，保留任务名/老师编辑入口与通关分 */
body[data-theme='cosmos'] .pack-play .pp-task-head {
  align-items: center !important; gap: 10px !important;
  min-height: 30px; padding: 4px 10px !important;
  background: rgba(255, 255, 255, 0.7) !important;
  border: 1px solid rgba(0, 150, 180, 0.18) !important;
  box-shadow: none !important;
}
body[data-theme='cosmos'] .pack-play .pp-task-titlewrap {
  display: flex; align-items: center; gap: 10px; min-width: 0;
}
body[data-theme='cosmos'] .pack-play .pp-task-topline { margin: 0 !important; flex: 0 0 auto; }
body[data-theme='cosmos'] .pack-play .pp-task-title {
  font-size: 13px !important; margin: 0 !important;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
body[data-theme='cosmos'] .pack-play .pp-task-desc,

body[data-theme='cosmos'] .pack-play .pp-task-reward,
body[data-theme='cosmos'] .pack-play .pp-kg-btn { display: none !important; }
body[data-theme='cosmos'] .pack-play .pp-task-meta { margin-left: auto; }
body[data-theme='cosmos'] .pack-play .pp-task-meta .pp-badge {
  font-size: 10px !important; padding: 1px 8px !important;
}
body[data-theme='cosmos'] .pack-play .pp-edit-title { font-size: 13px !important; max-width: 240px; }

/* 三阶段页签：三等分、收紧高度 */
body[data-theme='cosmos'] .pack-play .pp-stages.holo-stages { height: 32px !important; }
body[data-theme='cosmos'] .pack-play .holo-stages .pp-stage-tab {
  padding: 5px 8px !important; font-size: 12px !important; gap: 7px !important;
}

/* 场景条 / 题头：都只占一行，别把题区往下挤 */
body[data-theme='cosmos'] .pack-play .holo-scene {
  min-height: 30px !important; max-height: 44px !important; overflow: hidden;
  padding: 5px 10px !important; font-size: 11px !important; line-height: 1.5 !important;
  background: rgba(8, 145, 178, 0.1) !important;
}
body[data-theme='cosmos'] .pack-play .holo-scene-text {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
body[data-theme='cosmos'] .pack-play .holo-stage-head { min-height: 30px !important; }
body[data-theme='cosmos'] .pack-play .holo-stage-title {
  font-size: 13px !important; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
body[data-theme='cosmos'] .pack-play .holo-stage-desc {
  font-size: 10px !important; margin: 1px 0 0 !important;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
body[data-theme='cosmos'] .pack-play .holo-kg-btn {
  padding: 4px 10px !important; font-size: 11px !important;
}

/* ---------- 深色题区：柔和蓝灰代码板，不再是一块死黑 ---------- */
body[data-theme='cosmos'] .pack-play .holo-arena {
  flex: 1 1 auto !important; min-height: 0 !important; overflow: auto;
  padding: 10px 14px 14px !important;
  background:
    repeating-linear-gradient(180deg, rgba(125, 211, 252, 0.025) 0 1px, transparent 1px 28px),
    #1e293b !important;
  border: 1px solid rgba(125, 211, 252, 0.18) !important;
  border-radius: 12px !important;
  box-shadow: inset 0 0 40px rgba(8, 145, 178, 0.05) !important;
}
body[data-theme='cosmos'] .pack-play .holo-arena-top {
  margin-bottom: 6px !important; font-size: 9px !important; opacity: 0.82;
}
body[data-theme='cosmos'] .pack-play .holo-arena-line { background: rgba(125, 211, 252, 0.16) !important; }
body[data-theme='cosmos'] .pack-play .pp-items { gap: 8px !important; }

/* StageRunner / .qt 自带的白卡与细框一律撤掉，题目直接铺在代码板上 */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.stage-runner) {
  background: transparent !important; border: 0 !important;
  padding: 0 !important; box-shadow: none !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt) {
  background: transparent !important; border: 0 !important;
  padding: 0 !important; box-shadow: none !important; color: #dbeafe !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-head),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-stem),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-title) {
  color: #dbeafe !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-points),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-badge) {
  color: #7dd3fc !important; background: rgba(8, 145, 178, 0.16) !important;
  border: 1px solid rgba(125, 211, 252, 0.28) !important; border-radius: 5px !important;
}

/* 选择题选项：白底 → 深玻璃；选中只留一道青色左边 + 半透明底 */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-options) {
  gap: 7px !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option) {
  background: rgba(255, 255, 255, 0.055) !important;
  border: 1px solid rgba(125, 211, 252, 0.17) !important;
  border-radius: 8px !important;
  padding: 7px 12px !important; margin-bottom: 0 !important;
  color: #dbeafe !important; font-size: 12px !important; line-height: 1.4 !important;
  box-shadow: none !important; transform: none !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option:hover:not(:disabled)) {
  background: rgba(8, 145, 178, 0.18) !important;
  border-color: rgba(34, 211, 238, 0.5) !important; transform: none !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.selected) {
  background: rgba(8, 145, 178, 0.3) !important;
  border-color: #22d3ee !important; color: #fff !important;
  box-shadow: inset 3px 0 0 #22d3ee !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.ok) {
  background: rgba(16, 185, 129, 0.18) !important;
  border-color: rgba(52, 211, 153, 0.6) !important; color: #a7f3d0 !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.bad) {
  background: rgba(239, 68, 68, 0.16) !important;
  border-color: rgba(248, 113, 113, 0.6) !important; color: #fecaca !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option > span:first-child),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option::before),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option .qt-tag) {
  background: rgba(255, 255, 255, 0.07) !important;
  border: 1px solid rgba(125, 211, 252, 0.25) !important;
  border-radius: 5px !important; color: #7dd3fc !important;
  font-style: normal !important; font-weight: 700 !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.selected > span:first-child),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.selected::before),
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-option.selected .qt-tag) {
  background: #0891b2 !important; border-color: #22d3ee !important; color: #fff !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-verdict) {
  color: #dbeafe !important; background: rgba(8, 145, 178, 0.14) !important; border-radius: 6px !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-arena :deep(.qt-hint) { color: #94a3b8 !important; }

/* ---------- 底部条：回到正常流，不再盖住选项 ---------- */
body[data-theme='cosmos'] .pack-play .holo-submit {
  position: static !important; z-index: auto !important;
  padding: 6px 12px !important; border-radius: 10px !important;
  background: linear-gradient(135deg, #22b8d6, #0e93b8) !important;
  box-shadow: 0 3px 12px rgba(8, 145, 178, 0.24) !important;
}
body[data-theme='cosmos'] .pack-play .holo-submit-btn {
  background: rgba(255, 255, 255, 0.2) !important;
  border: 1px solid rgba(255, 255, 255, 0.7) !important; color: #fff !important;
  padding: 4px 16px !important; font-size: 11px !important;
}

/* ---------- 顶栏右侧按钮：别被屏的 14px 圆角吃掉 ---------- */
body[data-theme='cosmos'] .pack-play .holo-bar { padding: 0 20px !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-title { max-width: 58vw !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-actions { right: 20px !important; gap: 8px !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-back,
body[data-theme='cosmos'] .pack-play .holo-bar-kg {
  white-space: nowrap !important; flex: 0 0 auto !important; opacity: 1 !important;
  font-size: 11px !important; padding: 4px 12px !important;
}
body[data-theme='cosmos'] .pack-play .holo-bar-kg {
  background: linear-gradient(135deg, #9d7bff, #6a4dff) !important;
  color: #fff !important; border: 1px solid rgba(160, 120, 255, 0.6) !important;
  box-shadow: 0 2px 8px rgba(106, 77, 255, 0.28) !important;
}

/* 左栏跟着收一点，四宫格别挤成一团 */
body[data-theme='cosmos'] .pack-play .pp-side { padding-right: 2px !important; }
body[data-theme='cosmos'] .pack-play .pp-match-card { padding: 7px 8px 6px 10px !important; }

/* 题区占右栏 ~58%（参考站约 47%，这里留一点余量给多题滚动），
   剩余高度自然落到题板之后，才不会在宽屏上出现「一大块深色板 + 底部条压住选项」。
   空题库时仍让骨架撑满，避免之前修过的「一条提示 + 大片空白」回潮。 */
body[data-theme='cosmos'] .pack-play .pp-main > .holo-arena { max-height: 58% !important; }
body[data-theme='cosmos'] .pack-play .pp-main:has(.holo-arena-empty) > .holo-arena {
  max-height: none !important;
}
/* 卡片库移除后，剩余高度交给底部条贴底 */
body[data-theme='cosmos'] .pack-play .pp-main > .holo-submit { margin-top: auto !important; }
/* 左栏报告行收紧，底部「关卡总结报告」不再被屏边切掉半行 */
body[data-theme='cosmos'] .pack-play .pp-report-row {
  padding: 5px 9px !important; margin-bottom: 4px !important;
}



/* ==========================================================================
   按 open2_3d 的真实结构重排（不是继续叠颜色）
   ChallengeView.vue：右栏是「一张 .stage-panel 浅卡」，.kg-btn 绝对定位浮在卡上，
     左栏固定 380px 且整体是 .info-panel 半透明圆角卡。
   Task11Stages.vue：深色 #1e293b 的 .puzzle-template 只包住代码本体，高度由内容决定；
     卡片库 .puzzle-bank 是它下方另一张浅卡，两者都坐在 rgba(240,248,252,.5)
     的 .stage-content 里；底部 .stage-btn 是 flex 拉伸后的全宽青条。
   之前把整个题区做成 flex:1 的深色大板，是「背景奇怪 / 比例丑」的根源。
   ========================================================================== */

/* ---------- 全息屏：8px 圆角 + 半透明白，四周能透出深空；扫描线 ---------- */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book.theme-book {
  width: min(96vw, 1600px) !important;
  border-radius: 8px !important;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.86) 0%, rgba(240, 248, 252, 0.9) 100%) !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book::before { display: none !important; }
@keyframes holoPlayScan { 0% { top: 30px } 100% { top: 100% } }
body[data-theme='cosmos'] .pack-play.theme-book.theme-book::after {
  content: ''; position: absolute; left: 0; right: 0; top: 30px; height: 2px;
  z-index: 11; pointer-events: none; opacity: 0.3;
  background: linear-gradient(90deg, transparent, rgba(0, 150, 180, 0.5), transparent);
  animation: holoPlayScan 5s linear infinite;
}

/* ---------- 顶栏：30px，两枚按钮各自绝对定位（参考 .back-btn / .metaverse-btn） ---------- */
body[data-theme='cosmos'] .pack-play .holo-bar { height: 30px !important; padding: 0 14px !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-title { font-size: 18px !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-actions {
  position: static !important; right: auto !important; width: 0 !important; height: 0 !important;
}
body[data-theme='cosmos'] .pack-play .holo-bar-back { position: absolute !important; right: 160px !important; }
body[data-theme='cosmos'] .pack-play .holo-bar-kg { position: absolute !important; right: 14px !important; }

/* ---------- 骨架：参考 .holo-body { 380px 1fr; gap:12; padding:12 } ---------- */
body[data-theme='cosmos'] .pack-play .pp-body {
  grid-template-columns: 380px minmax(0, 1fr) !important;
  gap: 12px !important; padding: 12px !important;
}
/* 左栏整体是一张 .info-panel 半透明卡 */
body[data-theme='cosmos'] .pack-play .pp-side {
  background: rgba(255, 255, 255, 0.6) !important;
  border: 1px solid rgba(0, 150, 180, 0.3) !important; border-radius: 8px !important;
  padding: 8px !important;
}
/* 四宫格参考 .career-card-bar 是左侧 3px 竖条，不是顶部横条 */
body[data-theme='cosmos'] .pack-play .pp-match-bar-top {
  right: auto !important; bottom: 0 !important; width: 3px !important; height: auto !important;
}

/* ---------- 右栏：整张 .stage-panel 浅卡，内部零 gap 连成 .stage-content ---------- */
body[data-theme='cosmos'] .pack-play .pp-main {
  position: relative !important; gap: 0 !important; padding: 0 !important;
  background: rgba(240, 248, 252, 0.45) !important;
  border: 1px solid rgba(0, 150, 180, 0.25) !important; border-radius: 8px !important;
  overflow: hidden !important;
}
/* 参考右栏第一行就是 stage-nav，没有任务信息卡（老师编辑仍在其它主题可用） */
body[data-theme='cosmos'] .pack-play .pp-main > .pp-task-head { display: none !important; }

/* .stage-nav */
body[data-theme='cosmos'] .pack-play .pp-stages.holo-stages {
  height: 34px !important; border: 0 !important;
  border-bottom: 1px solid rgba(0, 150, 180, 0.3) !important;
  border-radius: 6px 6px 0 0 !important; background: rgba(240, 248, 252, 0.8) !important;
}
body[data-theme='cosmos'] .pack-play .holo-stages .pp-stage-tab {
  border-right: 0 !important; border-bottom: 2px solid transparent !important;
  padding: 8px 4px !important; font-size: 12px !important;
}

/* .stage-indicator：一行任务描述，无边框无圆角 */
body[data-theme='cosmos'] .pack-play .holo-scene {
  min-height: 0 !important; max-height: none !important; overflow: visible !important;
  border: 0 !important; border-bottom: 1px solid rgba(0, 150, 180, 0.12) !important;
  border-radius: 0 !important; padding: 6px 12px !important;
  background: linear-gradient(90deg, rgba(0, 184, 212, 0.08), transparent) !important;
  font-size: 13px !important; font-weight: 600 !important; color: #0e7490 !important;
}
body[data-theme='cosmos'] .pack-play .holo-scene-tag { display: none !important; }
body[data-theme='cosmos'] .pack-play .holo-scene-text {
  display: block !important; -webkit-line-clamp: unset !important;
}

/* .stage-header */
body[data-theme='cosmos'] .pack-play .holo-stage-head {
  min-height: 0 !important; padding: 12px 130px 0 16px !important;
  background: transparent !important;
}
body[data-theme='cosmos'] .pack-play .holo-stage-title { font-size: 16px !important; font-weight: 700 !important; }
body[data-theme='cosmos'] .pack-play .holo-stage-desc { font-size: 12px !important; margin-top: 4px !important; }
/* .kg-btn 浮在面板右上，不占布局高度 */
body[data-theme='cosmos'] .pack-play .holo-kg-btn {
  position: absolute !important; top: 68px !important; right: 8px !important; z-index: 20 !important;
  padding: 6px 16px !important; font-size: 13px !important; font-weight: 600 !important;
  background: rgba(255, 255, 255, 0.85) !important;
  border: 1px solid rgba(0, 150, 180, 0.4) !important; border-radius: 6px !important;
}

/* .stage-content：浅蓝底由 .pp-main 提供。参考里各块都是自然高度，
   flex 剩余空间落在 .stage-btn 之后（屏底一小条留白），不是塞进题区把
   深色板和卡片库拉开。题目多时才限高滚动；空题库仍撑满整个面板。 */
body[data-theme='cosmos'] .pack-play .pp-main > .holo-arena {
  flex: 0 1 auto !important; max-height: 62% !important; min-height: 0 !important;
  background: transparent !important; border: 0 !important; border-radius: 0 !important;
  box-shadow: none !important; padding: 12px 16px !important; overflow: auto !important;
}
body[data-theme='cosmos'] .pack-play .pp-main:has(.holo-arena-empty) > .holo-arena {
  flex: 1 1 auto !important; max-height: none !important;
}
body[data-theme='cosmos'] .pack-play .holo-arena-top { display: none !important; }

/* .puzzle-template：深色只包题目本体，高度由内容决定 */
body[data-theme='cosmos'] .pack-play .holo-q {
  background: #1e293b !important; border-radius: 10px !important;
  padding: 16px 20px !important; margin-bottom: 12px !important;
}
body[data-theme='cosmos'] .pack-play .holo-q + .holo-q { margin-top: 0 !important; }
body[data-theme='cosmos'] .pack-play .holo-arena-empty {
  background: #1e293b !important; border-radius: 10px !important; min-height: 220px !important;
}
body[data-theme='cosmos'] .pack-play .holo-arena-empty small { color: #94a3b8 !important; }
body[data-theme='cosmos'] .pack-play .holo-empty-go {
  background: rgba(8, 145, 178, 0.2) !important; color: #7dd3fc !important;
  border-color: rgba(125, 211, 252, 0.5) !important;
}


/* .stage-btn：flex 拉伸成全宽青条 */
body[data-theme='cosmos'] .pack-play .pp-main > .holo-submit {
  margin: 0 16px 16px !important; padding: 8px 20px !important;
  font-size: 13px !important; border-radius: 6px !important;
  background: linear-gradient(135deg, #00b8d4, #0096b8) !important;
}
body[data-theme='cosmos'] .pack-play .holo-submit-btn { background: rgba(255, 255, 255, 0.2) !important; }
body[data-theme='cosmos'] .pack-play .pp-practice {
  margin: 0 16px 8px !important; background: rgba(255, 255, 255, 0.7) !important;
}

@media (max-width: 1080px) {
  body[data-theme='cosmos'] .pack-play .pp-body { grid-template-columns: minmax(0, 1fr) !important; }
}




/* ==========================================================================
   闯关页顶栏与底部收口（按"使用者正在做题"的动线）
   · 标题不再是一块浅色贴片：全局 paper-300 曾落到 .holo-bar-title 上，
     这里彻底透明化，文字直接压在屏的同一层材质上。
   · 屏顶 1px 白高光 / 顶部扫描线 / 顶栏自身渐变全部去掉，标题上方不留白边。
   · 两枚全局入口分列左右并垂直居中：之前包在 0×0 容器里做 absolute 却没给 top，
     按钮掉到阶段页签那一行，看起来"位置很乱"。
   · 面板里第二个「知识图谱」已删，做题时的图谱入口统一在顶栏右侧。
   ========================================================================== */
body[data-theme='cosmos'] .pack-play.theme-book.theme-book.theme-book {
  border: 0 !important;
  box-shadow: 0 18px 54px rgba(0, 0, 0, 0.42), 0 0 72px rgba(8, 145, 178, 0.14) !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book::before { display: none !important; }
body[data-theme='cosmos'] .pack-play.theme-book.theme-book::after { top: 40px !important; opacity: 0.16 !important; }

body[data-theme='cosmos'] .pack-play .holo-bar {
  height: 40px !important;
  background: transparent !important;
  border: 0 !important;
  border-bottom: 1px solid rgba(0, 150, 180, 0.14) !important;
  letter-spacing: 0 !important;
  justify-content: center !important;
}
body[data-theme='cosmos'] .pack-play.theme-book.theme-book .holo-bar-title,
body[data-theme='cosmos'] .pack-play .holo-bar-title {
  background: transparent !important; background-image: none !important;
  border: 0 !important; box-shadow: none !important;
  padding: 0 !important; margin: 0 !important; border-radius: 0 !important;
  font-size: 16px !important; font-weight: 600 !important; letter-spacing: 0 !important;
  line-height: 1.2 !important; color: #0e7490 !important;
  text-shadow: 0 1px 0 rgba(255, 255, 255, 0.7);
}
body[data-theme='cosmos'] .pack-play .holo-bar-actions {
  position: static !important; width: 0 !important; height: 0 !important; right: auto !important;
}
body[data-theme='cosmos'] .pack-play .holo-bar-back,
body[data-theme='cosmos'] .pack-play .holo-bar-kg {
  position: absolute !important; top: 50% !important; transform: translateY(-50%) !important;
  margin: 0 !important; z-index: 3 !important; height: 24px !important;
  line-height: 1 !important; font-size: 11px !important; font-weight: 500 !important;
  border-radius: 6px !important; white-space: nowrap !important; opacity: 1 !important;
}
body[data-theme='cosmos'] .pack-play .holo-bar-back {
  left: 14px !important; right: auto !important; padding: 0 12px !important;
  background: rgba(0, 150, 180, 0.07) !important;
  border: 1px solid rgba(0, 150, 180, 0.28) !important; color: #0e7490 !important;
  box-shadow: none !important;
}
body[data-theme='cosmos'] .pack-play .holo-bar-kg {
  right: 14px !important; left: auto !important; padding: 0 12px !important;
  background: rgba(14, 116, 144, 0.9) !important;
  border: 1px solid rgba(14, 116, 144, 0.55) !important; color: #fff !important;
  box-shadow: none !important;
}
body[data-theme='cosmos'] .pack-play .holo-kg-btn { display: none !important; }
body[data-theme='cosmos'] .pack-play .holo-stage-head { padding: 12px 16px 10px !important; }


/* 右栏不再被拉伸成「一张装了 200px 空气的大卡」：内容多高就多高，
   屏底留白与屏同色，学生视线留在题目上；左栏信息多，仍铺满屏高。 */
body[data-theme='cosmos'] .pack-play .pp-main {
  align-self: start !important;
  background: transparent !important;
  border: 0 !important; border-radius: 0 !important;
}
body[data-theme='cosmos'] .pack-play .pp-stages.holo-stages {
  border-radius: 0 !important;
}
body[data-theme='cosmos'] .pack-play .pp-side {
  padding-bottom: 16px !important; overflow-y: auto !important;
  scrollbar-width: thin; scrollbar-color: rgba(8, 145, 178, 0.3) transparent;
}
body[data-theme='cosmos'] .pack-play .pp-side::-webkit-scrollbar { width: 4px; }
body[data-theme='cosmos'] .pack-play .pp-side::-webkit-scrollbar-thumb {
  background: rgba(8, 145, 178, 0.3); border-radius: 4px;
}
/* 纸质主题：底部常驻条移除后，题区不再 flex 撑到满高留一块卡内空白，
   剩余高度留给页面底部。
   ⚠️ 必须是 0 0 auto（不可收缩）：写成 0 1 auto 时，一个阶段多道题
   （pp-items 实测 1285px）会被外层 flex 压回容器高度，内容溢出叠在一起，
   表现为"题目看不到 / 题叠题"。滚动交给 .pp-main（overflow-y:auto）。 */
body:not([data-theme='cosmos']) .pack-play .holo-arena { flex: 0 0 auto !important; }

</style>
