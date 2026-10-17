# ABL02离线分解与逐题断点恢复

用户明确允许复用已分解旧提示词结果，不重新分解；先3000题离线分解写Array，再下游读取。Rollback5d370eb，baseline-before-offline-decomposition-20261017。

专用脚本experiment/experiment_script/ablation/ABL02-dsrr-only/decompose_questions.py，运行副本置ABL02 owner。只DeepSeek deepseek-flash，thinking按ds_llm配置，剩余未调用题采用few-shot user模板。原始共享00_1000_query/01_corpora/index不修改；全字段增强副本保留每题内容并新增decomposed_questions字符串Array及decomposition_metadata。

输出owner/decomposed-questions/items/<dataset>/<id>.json；每题立刻原子落盘；同名hotpotqa.jsonl、two_wiki.jsonl、musique.jsonl定期/退出时由canonical顺序合并。已有有效Array且身份匹配直接跳过，已有responded stop且合法plan提取复用；此前started/uncertain绝不自动重发。Array无效/重复原题/重复子问题不会伪称完成。--reuse-only不调用，--preflight-only核对3000题身份。

全局原3000次账本复用，不清零；最多剩2416新调用，单题一次且无retry。旧1次unknown依旧计cap并明确missing，未得到Array不能填假值。遇5连续失败安全停止。仅原始question给planner，Gold内容只用于输出字段保留、不传模型。

DSRR.run新增显式decomposed_questions入参，提供时完全绕过planner，offline_decomposition事件不伪造调用；src/hipporag/offline_decomposition.py提供load_runtime_questions，只投影id/question/Array（不传播answers/contexts/Gold），answer_offline拒绝缺Array而不回退在线分解。旧在线实验runner保留只读历史且不重启；先完成离线预处理，再迁移正式下游执行器采用此接口。未说明恢复全量已发生。

selection hold；旧plan/newfewshot混合版本显式标记，无提示词质量提升宣称、不修改论文。外部未知题需要后续人类明确允许才可补发，不自动超预算。
