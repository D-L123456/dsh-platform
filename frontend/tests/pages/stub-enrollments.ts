// 页面冒烟用的 @/api/enrollments 桩：内存里维护「我的课程」
import courses from './fixtures/courses.json'

let mine: any[] = []

export async function listMyCourses(): Promise<any> {
  return { count: mine.length, courses: mine.map((c) => ({ ...c })) }
}

export async function enrollCourse(courseId: string): Promise<any> {
  const c: any = (courses as any).courses.find((x: any) => x.id === courseId)
  if (!mine.find((m) => m.id === courseId)) {
    mine.push({
      id: courseId,
      name: c?.name || courseId,
      direction: c?.direction,
      stats: c?.stats,
      role: 'student',
      tasks_completed: 0,
      avg_score: 0,
      progress_percent: 0,
    })
  }
  return { ok: true, course_id: courseId, enrolled: true }
}

export async function unenrollCourse(courseId: string): Promise<any> {
  mine = mine.filter((m) => m.id !== courseId)
  return { ok: true, course_id: courseId, enrolled: false }
}

export async function enrollmentStatus(courseId: string): Promise<any> {
  return { course_id: courseId, enrolled: !!mine.find((m) => m.id === courseId) }
}
