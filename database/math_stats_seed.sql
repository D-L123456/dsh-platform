-- 高一数学：成绩统计实验数据（种子）
-- 可重复执行（幂等）。

INSERT INTO students (sid, name, class_name)
SELECT 'S01', '张明', '高一(1)班'
WHERE NOT EXISTS (SELECT 1 FROM students WHERE sid = 'S01');

INSERT INTO students (sid, name, class_name)
SELECT 'S02', '李华', '高一(1)班'
WHERE NOT EXISTS (SELECT 1 FROM students WHERE sid = 'S02');

INSERT INTO students (sid, name, class_name)
SELECT 'S03', '王芳', '高一(1)班'
WHERE NOT EXISTS (SELECT 1 FROM students WHERE sid = 'S03');

INSERT INTO students (sid, name, class_name)
SELECT 'S04', '赵强', '高一(2)班'
WHERE NOT EXISTS (SELECT 1 FROM students WHERE sid = 'S04');

INSERT INTO scores (sid, subject, score, exam_no)
SELECT 'S01', '数学', 92, 1
WHERE NOT EXISTS (SELECT 1 FROM scores WHERE sid = 'S01' AND subject = '数学' AND exam_no = 1);

INSERT INTO scores (sid, subject, score, exam_no)
SELECT 'S02', '数学', 78, 1
WHERE NOT EXISTS (SELECT 1 FROM scores WHERE sid = 'S02' AND subject = '数学' AND exam_no = 1);

INSERT INTO scores (sid, subject, score, exam_no)
SELECT 'S03', '数学', 85, 1
WHERE NOT EXISTS (SELECT 1 FROM scores WHERE sid = 'S03' AND subject = '数学' AND exam_no = 1);

INSERT INTO scores (sid, subject, score, exam_no)
SELECT 'S04', '数学', 66, 1
WHERE NOT EXISTS (SELECT 1 FROM scores WHERE sid = 'S04' AND subject = '数学' AND exam_no = 1);
