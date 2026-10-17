# ABL02离线数组full恢复

用户明确在分解未全部完成时即并行启动4组full，canonical4×3×1000=12000，已有成功题跳过。Rollbackbeb92d7/tag baseline-before-offline-full-resume-20261017。

新offline_full_dataset.py/queue.py运行副本owner/offline-full-scripts和controller，输出owner/offline-full/<dataset>，原contract和584成功结果只读保留。每题扫描新结果、feedback-v2、原结果，成功且qid/question/condition/已登记fingerprint匹配跳过。验证旧index/runtime/canonical/native/dense/QA model/endpoint/初始及rescue配额/SEF阈值一致；旧不同1200预算及提示词按用户批准heterogeneous reuse标记，无严格统一预算质量宣称。

DSRR只answer_offline输入persisted数组；不导入QuestionPlanner、不加载DS_API_KEY、不发送外部请求。每题等待decomposed-questions/items/<dataset>/<id>.json原子文件，投影仅id/question/Array，缺失则5s poll最多30min后明确stop，绝不fallback在线分解。分解3线程独立继续；QA单dataset共享一sealed index/workers5，datasets串行。

4组C001/C101/C011/C111。DCD off初始20Native/rescue10Native；on初始15+5/rescue5+5；SEF仅初始native tail exclusive，Dense免筛；模型Qwen false/output2000。保留单题输出隔离、系统性错误保护及固定1000分母失败对账。旧四组不跑。直接full human_authorized_gate_skip沿用，不把此前退化称pass。不更新manuscript/selection hold。
