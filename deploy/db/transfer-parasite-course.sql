-- =============================================================================
-- 把「兽医寄生虫学」(c-xjp59n) 从 teacher01 抽离，整体转给新账号 teacher_sun
--
-- 一次性运维脚本，幂等：重复执行不会重复建号，也不会改错别的课。
-- 涉及四件事：
--   1) 建 teacher_sun（教师角色，初始密码 123456，bcrypt）
--   2) courses.owner_id      : 24(teacher01) -> teacher_sun
--   3) classes.teacher_id    : 该课下的 2 个动物医学班 -> teacher_sun
--   4) course_enrollments    : 删掉 teacher01 在这门课的授课选课，
--                              给 teacher_sun 建一条 role='teacher' 的选课
--
-- 只动 course_id='c-xjp59n' 相关行；其余 3 门课、其他班级、104 名学生不受影响。
--
-- 回滚见文件末尾注释。
-- =============================================================================
\set ON_ERROR_STOP on
BEGIN;

-- 1) 账号（不存在才建；已存在则复用，不覆盖密码）
INSERT INTO users (username, name, role, password_hash, direction, "class", created_at, updated_at)
SELECT 'teacher_sun',
       '孙老师',
       'teacher',
       '$2b$12$gQH98BNLAQrLWFOYmZGe2u65Pz5nKQPWfZnziRbYp7KHLV1YqFkZK',  -- 123456
       '动物医学（兽医方向）',
       '动物医学教研室',
       NOW(),
       NOW()
WHERE NOT EXISTS (SELECT 1 FROM users WHERE lower(username) = 'teacher_sun');

-- 2) 课程归属
UPDATE courses
   SET owner_id  = (SELECT id FROM users WHERE lower(username) = 'teacher_sun'),
       updated_at = NOW()
 WHERE id = 'c-xjp59n';

-- 3) 班级归属（仅本课下的班）
UPDATE classes
   SET teacher_id = (SELECT id FROM users WHERE lower(username) = 'teacher_sun')
 WHERE course_id = 'c-xjp59n';

-- 4) 授课选课记录交接：先清 teacher01 的，再给 teacher_sun 建
DELETE FROM course_enrollments
 WHERE course_id = 'c-xjp59n'
   AND user_id = (SELECT id FROM users WHERE username = 'teacher01');

INSERT INTO course_enrollments (user_id, course_id, role, active, enrolled_at, source)
SELECT (SELECT id FROM users WHERE lower(username) = 'teacher_sun'),
       'c-xjp59n', 'teacher', TRUE, NOW(), 'transfer'
ON CONFLICT (user_id, course_id)
DO UPDATE SET role = 'teacher', active = TRUE;

COMMIT;

-- 执行后自查
SELECT c.id,
       c.name,
       u.username AS owner,
       (SELECT count(*) FROM classes k WHERE k.course_id = c.id) AS classes,
       (SELECT string_agg(k.code || '：' || du.username, ' / ')
          FROM classes k JOIN users du ON du.id = k.teacher_id
         WHERE k.course_id = c.id) AS class_teachers
  FROM courses c JOIN users u ON u.id = c.owner_id
 WHERE c.id = 'c-xjp59n';

-- -----------------------------------------------------------------------------
-- 回滚（把课与班还给 teacher01，删掉 teacher_sun 在这门课的选课）：
--   BEGIN;
--   UPDATE courses SET owner_id = 24 WHERE id = 'c-xjp59n';
--   UPDATE classes SET teacher_id = 24 WHERE course_id = 'c-xjp59n';
--   DELETE FROM course_enrollments
--    WHERE course_id = 'c-xjp59n'
--      AND user_id = (SELECT id FROM users WHERE lower(username) = 'teacher_sun');
--   INSERT INTO course_enrollments (user_id, course_id, role, active, enrolled_at, source)
--   VALUES (24, 'c-xjp59n', 'teacher', TRUE, NOW(), 'transfer')
--   ON CONFLICT (user_id, course_id) DO UPDATE SET role = 'teacher', active = TRUE;
--   COMMIT;
-- -----------------------------------------------------------------------------
