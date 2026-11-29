"""5C 专家团（蜂群协作）：roles 配置 + engine 编排，二者共用一套逻辑。

    roles.py   —— 3 角色 × 4 个 C = 12 个席位的人格、检索式、评分量规
    engine.py  —— 入场探查 / 交流调度 / 评审报告，产出结构化过程事件

事件协议（SSE 帧 data 为 JSON）：
    stage          入场/生成进度       {pct, step}
    thought        专家思考与自述       {seat, phase, level}
    tool           联网检索             {query, links, phase, ok}
    handoff        agent 间交接         to 字段指向接收方
    debate         评审官的存疑/分歧     to 字段指向接收方
    message_delta  正式发言的正文分片   仅 SSE，不落库
    message        完整正式发言         落库，供刷新回放
    report         最终评审报告         payload.report
    error / done   流状态
"""

from app.services.swarm import engine, roles  # noqa: F401

__all__ = ["engine", "roles"]
