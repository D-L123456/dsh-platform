"""生成演示课程包：数据库系统原理（db-demo）。

4 关 · 12 任务 · 48 道题 · 16 个知识点。
所有字符串用单引号，避免中英文双引号互相截断。
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path('D:/DSH/backend')))

CID = 'db-demo'
NAME = '数据库系统原理'


def node(nid, name, parent=None, desc=''):
    return {'id': nid, 'name': name, 'parent': parent, 'description': desc, 'goal': '', 'resources': []}


NODES = [
    node('c1', '数据库基础', None, '从数据模型到 SQL 的第一层认知'),
    node('c1-1', '数据模型与三级模式', 'c1'),
    node('c1-2', '关系代数', 'c1'),
    node('c1-3', 'SQL 入门', 'c1'),
    node('c2', '表设计与约束', None, '把业务需求翻译成合理的表结构'),
    node('c2-1', '函数依赖与范式', 'c2'),
    node('c2-2', '主键外键与完整性', 'c2'),
    node('c2-3', '索引原理', 'c2'),
    node('c3', '查询与优化', None, '写得对，还要跑得快'),
    node('c3-1', '多表连接', 'c3'),
    node('c3-2', '聚合与子查询', 'c3'),
    node('c3-3', '执行计划', 'c3'),
    node('c4', '事务与安全', None, '并发下的正确性'),
    node('c4-1', 'ACID 与隔离级别', 'c4'),
    node('c4-2', '锁与并发控制', 'c4'),
    node('c4-3', '权限与审计', 'c4'),
]

EDGES = [
    {'source': 'c1-1', 'target': 'c1-2', 'rel': 'prerequisite'},
    {'source': 'c1-2', 'target': 'c1-3', 'rel': 'related'},
    {'source': 'c2-1', 'target': 'c2-2', 'rel': 'prerequisite'},
    {'source': 'c2-3', 'target': 'c3-3', 'rel': 'related'},
    {'source': 'c3-1', 'target': 'c3-2', 'rel': 'prerequisite'},
    {'source': 'c4-1', 'target': 'c4-2', 'rel': 'prerequisite'},
]


def ch(stem, options, answer, explain=''):
    return {'type': 'choice', 'title': '单选题', 'points': 100,
            'payload': {'stem': stem, 'options': options, 'answer': answer, 'explain': explain},
            'tags': [], 'draft': False}


def mc(stem, options, answers, explain=''):
    return {'type': 'multi_choice', 'title': '多选题', 'points': 100,
            'payload': {'stem': stem, 'options': options, 'answers': answers, 'explain': explain},
            'tags': [], 'draft': False}


def jd(stem, answer, explain=''):
    return {'type': 'judge', 'title': '判断题', 'points': 100,
            'payload': {'stem': stem, 'answer': answer, 'explain': explain},
            'tags': [], 'draft': False}


def fb(stem, accept, explain=''):
    return {'type': 'fill_blank', 'title': '填空题', 'points': 100,
            'payload': {'stem': stem, 'blanks': [{'accept': [accept]}], 'explain': explain},
            'tags': [], 'draft': False}


def sa(stem, reference, rubric, explain=''):
    return {'type': 'short_answer', 'title': '简答题', 'points': 100,
            'payload': {'stem': stem, 'reference': reference,
                        'rubric': [{'point': p, 'score': s} for p, s in rubric], 'explain': explain},
            'tags': [], 'draft': False}


T = {
    '1.1': {
        0: [
            ch('关系数据库中，一个关系对应的是？',
               ['一张二维表', '一个索引', '一个视图', '一条记录'], 0,
               '关系模型里关系就是二维表，行是元组，列是属性。'),
            jd('三级模式中的外模式，面向的是具体用户的应用视图。', True,
               '外模式是用户看到的局部视图，模式是全局逻辑结构，内模式是物理存储。'),
        ],
        1: [
            mc('下列属于数据库三级模式的有？',
               ['外模式', '模式', '内模式', '存储模式'], [0, 1, 2],
               '标准三级模式为外模式、模式、内模式。'),
            fb('保证数据与程序相互独立的机制称为____。', '三级模式'),
        ],
        2: [
            sa('简述数据逻辑独立性是什么，靠什么机制实现。',
               '逻辑独立性指模式改变（增表、加字段）时外模式和应用程序可以不变。靠外模式与模式之间的二级映像实现：模式变化时只需调整映像。',
               [('说出逻辑独立性定义', 50), ('指出外模式与模式的映像', 50)]),
        ],
    },
    '1.2': {
        0: [
            ch('关系代数中，从关系中选出满足条件的元组的运算是？',
               ['选择', '投影', '连接', '并'], 0, '选择按行过滤，投影按列截取。'),
            jd('投影运算会减少列数，但不会减少元组个数。', False,
               '投影后可能出现重复元组，关系要求去重，元组数可能减少。'),
        ],
        1: [
            mc('下列属于集合运算的有？',
               ['并', '差', '笛卡尔积', '投影'], [0, 1, 2],
               '并、差、交、笛卡尔积属于集合运算，投影和选择是关系专用运算。'),
            fb('自然连接会自动去掉重复的____。', '属性'),
        ],
        2: [
            sa('两张表做自然连接前，为什么要确认同名属性语义一致？',
               '自然连接按同名属性做等值匹配。同名但语义不同（一个人名、一个课程名）时，连接结果会按值相等错误配对，产生大量无意义数据。',
               [('说明自然连接按同名属性匹配', 50), ('指出语义冲突的后果', 50)]),
        ],
    },
    '1.3': {
        0: [
            ch('查询所有学生姓名和年龄的 SQL 是？',
               ['SELECT name, age FROM student', 'SELECT * FROM student WHERE age',
                'GET name, age FROM student', 'SELECT name age FROM student'], 0,
               'SELECT 列名 FROM 表名是最基本形式。'),
            jd('WHERE 子句用于对分组后的结果做过滤。', False,
               'WHERE 在分组前过滤行，分组后过滤用 HAVING。'),
        ],
        1: [
            mc('执行顺序早于 GROUP BY 的子句有？',
               ['FROM', 'WHERE', 'HAVING', 'ORDER BY'], [0, 1],
               '顺序是 FROM、WHERE、GROUP BY、HAVING、SELECT、ORDER BY。'),
            fb('查询结果去重使用关键字____。', 'DISTINCT'),
        ],
        2: [
            sa('写出查询选修了课程的学生人数（按学号去重）的 SQL。',
               'SELECT COUNT(DISTINCT sno) FROM sc;',
               [('使用 COUNT', 40), ('对学号 DISTINCT', 40), ('表名正确', 20)]),
        ],
    },
    '2.1': {
        0: [
            ch('若 A 决定 B，B 决定 C，则 A 决定 C 属于？',
               ['传递函数依赖', '部分函数依赖', '平凡依赖', '多值依赖'], 0,
               '这就是传递依赖的定义。'),
            jd('第二范式要求非主属性完全依赖于候选键。', True),
        ],
        1: [
            mc('关系模式达到 3NF 通常意味着？',
               ['满足 2NF', '消除非主属性对码的传递依赖', '一定满足 BCNF', '不存在任何冗余'], [0, 1],
               '3NF 在 2NF 基础上消除传递依赖；BCNF 更严格。'),
            fb('每个属性都不可再分时，该关系满足____。', '1NF'),
        ],
        2: [
            sa('关系 R(学号,课程号,教师名,教师办公室) 存在什么问题，如何分解？',
               '教师办公室只依赖教师名，而教师名依赖课程号，属于传递依赖，会有冗余和更新异常。可分解为 R1(学号,课程号,教师名) 与 R2(教师名,教师办公室)。',
               [('指出传递依赖', 40), ('说明冗余或更新异常', 30), ('给出分解', 30)]),
        ],
    },
    '2.2': {
        0: [
            ch('外键约束主要保证的是？',
               ['参照完整性', '实体完整性', '用户自定义完整性', '域完整性'], 0,
               '主键保证实体完整性，外键保证参照完整性。'),
            jd('一张表可以定义多个主键。', False, '主键只能有一个，但可由多列组成联合主键。'),
        ],
        1: [
            mc('下列操作可能违反参照完整性的有？',
               ['删除被引用的父表行', '在子表插入不存在的父键', '更新父表主键', '在父表插入新行'], [0, 1, 2]),
            fb('父表删除时子表对应行也删除的外键动作是____。', 'CASCADE'),
        ],
        2: [
            sa('订单表给 user_id 建外键有什么好处，为什么又不宜随便加级联删除？',
               '外键能防止订单指向不存在的用户。但级联删除会在删用户时把历史订单一起删掉，订单属财务凭证需要留痕，通常改用 RESTRICT 或软删除。',
               [('说明外键防脏数据', 40), ('指出级联删除的业务风险', 40), ('给出替代方案', 20)]),
        ],
    },
    '2.3': {
        0: [
            ch('B+ 树索引比 B 树更适合数据库的主要原因是？',
               ['非叶子节点不存数据，扇出更大、层高更低', '支持哈希查找', '占用内存更少', '不需要维护'], 0),
            jd('在 WHERE 中对索引列使用函数，通常仍能命中该索引。', False,
               '对列做函数运算会让索引失效，除非建的是函数索引。'),
        ],
        1: [
            mc('下列条件通常能有效利用 B+ 树索引的有？',
               ['WHERE id = 10', 'WHERE name LIKE 张%', 'WHERE name LIKE %张', 'WHERE age > 18'], [0, 1, 3],
               '前置通配符无法利用有序性，会退化为全表扫描。'),
            fb('联合索引 (a,b,c) 无法命中仅 WHERE ____ = ? 的查询。', 'c'),
        ],
        2: [
            sa('一张表 500 万行查询很慢，给出排查步骤与优化方向。',
               '先看执行计划确认是否全表扫描、扫描行数与预估是否偏差；再检查过滤条件能否命中索引、有无函数运算或隐式转换；然后调整联合索引顺序或用覆盖索引减少回表；最后评估分区与归档。',
               [('看执行计划', 30), ('检查索引命中与失效原因', 30), ('覆盖索引或联合索引', 20), ('分区归档', 20)]),
        ],
    },
    '3.1': {
        0: [
            ch('LEFT JOIN 与 INNER JOIN 的差别是？',
               ['左表全部保留，右表无匹配时填空值', '右表全部保留', '两者完全等价', 'LEFT JOIN 不能带条件'], 0),
            jd('笛卡尔积后加 WHERE 过滤，结果一定等价于 INNER JOIN。', False,
               '多数情况下等价，但外连接语义不同，且笛卡尔积有严重性能风险。'),
        ],
        1: [
            mc('多表连接出现结果行数暴增的常见原因有？',
               ['一对多关系未加限制', '漏写连接条件导致笛卡尔积', '连接键类型不一致', '使用了索引'], [0, 1, 2]),
            fb('三表连接至少需要____个连接条件才能避免笛卡尔积。', '2'),
        ],
        2: [
            sa('查询每个学生及选修课程数（没选课显示 0），为什么用 LEFT JOIN 加 COUNT(列) 而不是 COUNT(*)?',
               'LEFT JOIN 保证无选课学生也保留一行。COUNT(*) 会把这条空行算成 1，COUNT(sc.cno) 只统计非 NULL，空行得 0，结果才正确。',
               [('说明 LEFT JOIN 保留左表', 40), ('说明 COUNT 两种写法的差异', 40), ('给出正确写法', 20)]),
        ],
    },
    '3.2': {
        0: [
            ch('HAVING 与 WHERE 的区别是？',
               ['HAVING 作用于分组后，WHERE 作用于分组前', '两者完全等价',
                'WHERE 只能用于视图', 'HAVING 不能带聚合函数'], 0),
            jd('SELECT 列表中的非聚合列，标准 SQL 要求出现在 GROUP BY 中。', True),
        ],
        1: [
            mc('下列属于聚合函数的有？',
               ['COUNT', 'SUM', 'AVG', 'DISTINCT'], [0, 1, 2], 'DISTINCT 是去重修饰符，不是聚合函数。'),
            fb('筛选平均分大于 80 的课程，应在 GROUP BY 后使用____子句。', 'HAVING'),
        ],
        2: [
            sa('相关子查询与不相关子查询的性能差异来自哪里？',
               '不相关子查询只算一次可复用；相关子查询引用外层列，外层每行都要重算，数据量大时可能退化成 N 次扫描，通常可改写为 JOIN 或先聚合再连接。',
               [('说明执行次数差异', 50), ('给出改写方向', 50)]),
        ],
    },
    '3.3': {
        0: [
            ch('执行计划中出现 Seq Scan 通常意味着？',
               ['全表顺序扫描', '索引扫描', '位图扫描', '并行扫描'], 0),
            jd('执行计划中预估行数与实际行数差距很大，说明统计信息可能过期。', True),
        ],
        1: [
            mc('会让优化器放弃索引的情况有？',
               ['返回结果占全表比例过高', '列上使用了函数', '隐式类型转换', '刚执行过 ANALYZE'], [0, 1, 2]),
            fb('查看执行计划的 SQL 关键字是____。', 'EXPLAIN'),
        ],
        2: [
            sa('一条查询从 2 秒优化到 50ms，除了加索引还可能做了什么，至少三点。',
               '覆盖索引减少回表、改写 SQL 结构（去 SELECT *、子查询改 JOIN）、更新统计信息让优化器选对路径、必要时加缓存或物化视图、拆分大事务。',
               [('覆盖索引或减少回表', 30), ('改写 SQL 结构', 30), ('统计信息或缓存', 40)]),
        ],
    },
    '4.1': {
        0: [
            ch('事务的隔离性主要解决什么问题？',
               ['并发事务之间的相互干扰', '断电后数据恢复', '约束不被违反', '查询变快'], 0),
            jd('READ COMMITTED 隔离级别下不会出现不可重复读。', False,
               'READ COMMITTED 允许不可重复读，REPEATABLE READ 及以上才避免。'),
        ],
        1: [
            mc('下列属于并发一致性异常的有？',
               ['脏读', '不可重复读', '幻读', '死锁'], [0, 1, 2],
               '死锁属于并发控制问题，不是数据一致性异常。'),
            fb('MySQL InnoDB 的默认隔离级别是____。', 'REPEATABLE READ'),
        ],
        2: [
            sa('银行转账场景下事务边界应该怎么划，为什么不能中途提交。',
               '扣款与入账必须在同一事务内：先校验余额并加锁，再扣减和增加，最后统一提交。中途提交会造成钱扣了但没到账的不一致，异常时无法回滚。',
               [('指出同一事务', 40), ('说明中途提交的后果', 40), ('提到锁或校验', 20)]),
        ],
    },
    '4.2': {
        0: [
            ch('乐观锁通常借助什么实现？',
               ['版本号或时间戳比对', '表级锁', '行级锁', '两阶段提交'], 0),
            jd('行级锁一定比表级锁快。', False, '行锁并发度高但开销大、易死锁，小表批量更新时表锁更划算。'),
        ],
        1: [
            mc('可能引发死锁的场景有？',
               ['两个事务以相反顺序更新同一批行', '长事务持有锁等待用户输入', '缺索引导致锁范围扩大', '只读事务'], [0, 1, 2]),
            fb('避免死锁的常见手段是让所有事务按____顺序访问资源。', '相同'),
        ],
        2: [
            sa('线上出现死锁告警，你怎么定位和处置？',
               '先看数据库死锁日志拿到两个事务的 SQL 与锁对象，确认加锁顺序；临时止血可 kill 掉长事务；根治是统一加锁顺序、缩短事务、补索引缩小锁范围。',
               [('看死锁日志', 40), ('止血手段', 30), ('根因修复', 30)]),
        ],
    },
    '4.3': {
        0: [
            ch('最小权限原则指的是？',
               ['只授予完成工作所必需的最小权限', '给所有人只读权限', '禁止使用超级用户', '定期改密码'], 0),
            jd('生产库的审计日志应与业务数据分开存储。', True,
               '同库存储时业务账号被攻破，审计记录也可能被篡改。'),
        ],
        1: [
            mc('属于数据库安全加固措施的有？',
               ['按角色授予权限', '开启审计日志', '连接强制加密', '把超级用户密码写进代码'], [0, 1, 2]),
            fb('SQL 注入的根本原因，是把用户输入当作____拼接进语句。', '代码'),
        ],
        2: [
            sa('为什么参数化查询能防注入，而转义引号不够可靠？',
               '参数化把 SQL 结构与数据分离传输，数据永远只当值，无法改变语法结构。转义依赖字符集与方言的正确性，宽字节、多语句等边界容易漏。',
               [('说明结构与数据分离', 50), ('指出转义方案的边界风险', 50)]),
        ],
    },
}

TASK_DEF = [
    (1, '1.1', '认识数据库与三级模式', ['c1-1'], '理解数据库为什么能替代文件系统'),
    (1, '1.2', '用关系代数描述查询', ['c1-2'], '把需求翻译成形式化运算'),
    (1, '1.3', '写出第一条 SQL', ['c1-3'], 'SELECT / WHERE / 去重'),
    (2, '2.1', '把需求设计成表', ['c2-1'], '函数依赖与范式判断'),
    (2, '2.2', '加上约束让脏数据进不来', ['c2-2'], '主外键与级联策略'),
    (2, '2.3', '给查询加一条索引', ['c2-3'], 'B+ 树与索引失效'),
    (3, '3.1', '多表连接的正确姿势', ['c3-1'], '内外连接与笛卡尔积陷阱'),
    (3, '3.2', '聚合与子查询', ['c3-2'], 'GROUP BY / HAVING'),
    (3, '3.3', '看懂执行计划', ['c3-3'], '从全表扫描到索引扫描'),
    (4, '4.1', '事务与隔离级别', ['c4-1'], 'ACID 与并发异常'),
    (4, '4.2', '锁与死锁处置', ['c4-2'], '乐观锁、行锁、死锁定位'),
    (4, '4.3', '权限、审计与注入防御', ['c4-3'], '最小权限与参数化查询'),
]

LV_META = {
    1: ('第一关 · 入门', '能读懂表结构、写出基础查询', 1),
    2: ('第二关 · 进阶', '独立完成表设计与索引设计', 2),
    3: ('第三关 · 综合', '能为慢查询定位并优化', 3),
    4: ('第四关 · 实战', '在并发与安全约束下交付', 4),
}

stages = {}
for _lv, tid, _n, _nodes, _d in TASK_DEF:
    data = T[tid]
    st = []
    for s_no, title in ((0, '基础'), (1, '进阶'), (2, '挑战')):
        items = data.get(s_no, [])
        for i, it in enumerate(items):
            it['id'] = f'{tid}-{s_no}-{i + 1}'
        st.append({'stage': s_no, 'title': title, 'items': items})
    stages[tid] = st

by_lv = {}
for lv_no, tid, name, nodes, desc in TASK_DEF:
    by_lv.setdefault(lv_no, []).append({
        'id': tid, 'name': name, 'description': desc,
        'reward': {'base': 100, 'bonus': 20 * lv_no},
        'estimate_minutes': 10 + lv_no * 5,
        'knowledge_nodes': nodes,
    })

levels = []
for lv_no in sorted(by_lv):
    title, goal, stars = LV_META[lv_no]
    levels.append({'lv': lv_no, 'title': title, 'description': '', 'goal': goal,
                   'badge': '', 'stars': stars, 'tasks': by_lv[lv_no]})

pack = {
    'pack_version': 1,
    'course': {
        'id': CID, 'name': NAME, 'direction': '数据库开发',
        'description': '从数据模型到事务并发，面向数据库开发岗位的系统训练。',
        'institution': '', 'term': '2026 秋',
        'theme': {'primary': '#3d2f22', 'secondary': '#8b5e34', 'accent': '#a8896a', 'background': '#f7f2e8'},
        'tags': ['数据库', 'SQL', '事务'],
    },
    'levels': levels,
    'ability_dims': [{'id': n['id'], 'name': n['name'], 'description': n['description']}
                     for n in NODES if not n['parent']],
    'task_ability': {},
    'outcomes': [
        {'id': 'o1', 'title': '数据库开发工程师（初级）', 'category': 'position',
         'requirements': {'c1': 70, 'c2': 65, 'c3': 60}},
        {'id': 'o2', 'title': '数据库应用系统开发', 'category': 'position',
         'requirements': {'c2': 70, 'c3': 70}},
        {'id': 'o3', 'title': '全国大学生计算机设计大赛·数据库应用', 'category': 'competition',
         'requirements': {'c3': 75, 'c4': 60}},
        {'id': 'o4', 'title': '蓝桥杯数据库赛道', 'category': 'competition',
         'requirements': {'c1': 80, 'c3': 70}},
        {'id': 'o5', 'title': 'openGauss 数据库认证 HCIA', 'category': 'certificate',
         'requirements': {'c1': 75, 'c2': 70, 'c4': 65}},
        {'id': 'o6', 'title': '数据库系统工程师·软考中级', 'category': 'certificate',
         'requirements': {'c1': 70, 'c2': 70, 'c3': 65, 'c4': 60}},
        {'id': 'o7', 'title': '查询优化方向科研训练', 'category': 'research',
         'requirements': {'c3': 80, 'c4': 70}},
        {'id': 'o8', 'title': '事务并发控制研究', 'category': 'research',
         'requirements': {'c4': 80}},
    ],
    'categories': {
        'competition': {'label': '竞赛', 'icon': '🏆'},
        'certificate': {'label': '证书', 'icon': '🎖️'},
        'research': {'label': '科研', 'icon': '🔬'},
        'position': {'label': '岗位', 'icon': '💼'},
    },
    'knowledge': {
        'nodes': NODES,
        'edges': EDGES,
        'task_node_map': {tid: nodes for _lv, tid, _n, nodes, _d in TASK_DEF},
    },
    'stages': stages,
    'env_templates': [],
    'agents': {},
}

out = Path('D:/DSH/packs') / f'{CID}.yaml'
out.write_text(
    '# 学科包：数据库系统原理（db-demo）\n# 演示用：结构 + 题目完整，学生进度由 make_demo_students.py 生成。\n\n'
    + yaml.safe_dump(pack, allow_unicode=True, sort_keys=False, width=120),
    encoding='utf-8',
)

from app.schemas.pack import SubjectPack

pk = SubjectPack.model_validate(yaml.safe_load(out.read_text(encoding='utf-8')))
n_items = sum(len(s.items) for v in pk.stages.values() for s in v)
print(f'已生成 {out.name}')
print(f'关卡 {len(pk.levels)} · 任务 {len(pk.all_tasks())} · 知识点 {len(pk.knowledge.nodes)} · 题目 {n_items}')
