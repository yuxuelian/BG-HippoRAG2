# NR01-r2拒答引用协议修复
rollback a808786；r1因answerable=false/answer=null附带有效引用被过严规则拒绝，中断10题，无质量结论。新规则允许拒答带context中有效引用，但不能有答案，不能写入成功历史；未知ID/重复ID仍报错。动态enum保留，检索/QA提示/配额/seed/预算未改。
同canonical1→10→100从首题重启，旧r1失败保留，不混用predictions。其他实验/服务约束同NR01，当前输出独立NR01-r2，source不覆盖。反复协议修复上限到本次，若再出现不可安全修复的协议错误停止并报告。
