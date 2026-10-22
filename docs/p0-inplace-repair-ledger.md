# P0 原位逐题修复 ledger

## P0-INPLACE-V1

- rollback_baseline: f8376c40beb2b3d43f64f99f44544425a5c6578e
- scope: experiment（不是experiment2）；三库Native5/DCS/EGR/组合/全题整链/无补检索/k1/k5/n+1/n+3及冻结配对和等K对照。
- operator authorization: 明确直接full无需再申请；尽量复用；优先缓存Top20与缓存分解；只重跑不一致方并覆盖原目录，不建新实验目录。
- human_authorized_gate_skip: true（不将省略门控标为通过）。本次用户明确指令覆盖通用技能默认的新目录、不覆盖和前置规模要求。
- recovery: 每次原子替换前复制原始字节至原封存根p0-original-backup，保留哈希；修复结果含snapshot/contract，重启只跳过已匹配结果。
- hypothesis: 固定cached Native20、ID-bound缓存分解、完整Dense候选和初始答案后，各臂只在声明开关/预算上不同。
- primary invariant: 所有题同源Top20；相同证据条件共用初始答案；DCS与组合Initial ID严格一致；无补检索initial=final；链式请求证据及分解与缓存一致。
- Gold: 从含Gold源记录建立严格allowlist投影；QA/路由/检索只读投影，Gold仅最终离线评分。
- model: Qwen3.5-9B-AWQ-4bit@127.0.0.1:9999；BGE-M3@12001；reranker@12002；tokenizer@12030。不生成新分解，不改提示/解码预算。
- topology: sequential dataset processes, one sealed index owner per process, workers=10 bounded in-flight tasks；不停止或改动用户正在运行的experiment2/外部基线。
- planned upper bound: 每数据集QA<=60000、检索过滤<=30000；正常远低于上限，一致结果零调用复用。全部loopback。
- source freeze: 本文档与repair_p0_inplace.py源代码提交后才执行QA。
- current selection: promote for protocol repair（三库逐题与备份审计完成，替换9811/30000主记录，原样复用20189；不按分数择优，也不声称新算法质量冠军）。
- final verification: 三库p0-final-audit与p0-independent-final-audit均pass；论文276个数据单元格与派生增益核验pass；嵌套及根清单原位重封存。
- actual new usage: QA22963次（含等K57）、检索过滤4967次；LLM errors0。MuSiQue tokenizer断连后原位恢复，成功题未重跑。
- final roots: 原full1000-three-datasets-v1三库runs与原native-controls-v2，不新建全量结果目录。原始字节/旧清单保存于p0-original-backup。
- manuscript: 保留作者当前表格与章节结构，回填EM63.3/64.4/40.4、增益8.9/9.5/13.7及相同起点方法解释。完整报告在外层review/P0原位修复完成报告-2026年10月22日.md。

注意：HotpotQA shared缓存是历史DeepSeek分解，正式旧表Qwen分解仅5/1000相同。按用户“使用缓存的问题分解”采用shared ID缓存；未接管题不使用分解，可直接复用，不全量盲目重跑。两库旧分解与缓存1000/1000相同。
