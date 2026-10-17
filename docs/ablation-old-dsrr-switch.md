# 切换旧版DSRR执行full

用户“新版存在问题 停止 执行旧版 新版已经执行的保留”。Rollback791b7e4/tag baseline-before-old-dsrr-full-20261017。
停止仅自有新版controller748557/dataset748559；旧输出保持。停止快照HotpotC001169原+415feedback-v2+136offline=720success，均不删除、不计旧版实验成功。

旧版定义src/hipporag/qa_rescue.py::SequentialRescue，非src/hipporag/dsrr.py。不包含新版resolve/binding/failure_type/retrieval-feedback route/recheck功能；原失败直接seed→检索→重答，原上下文/成功history累积，每子题最多3补救及原题final/fallback。
唯一旧engine改动run新增decomposed_questions显式参数，提供时跳过plan模型调用（不伪造calls）；旧回答/seed/验证/预算逻辑不动。读取已保存Array，Qwen其余所有LLM，专用DeepSeek预处理继续独立。缺Arraypoll最多30min。

old_dsrr_dataset/queue写owner/old-dsrr-full，使用old-dsrr-scripts独立副本，不读取新版success跳过。4组C001/C101/C011/C111三集各1000=12000。数据集串行、单sealed index/workers5、Native20或15+Dense5、SEF初始tail-exclusive保持；旧版输出格式异常按题失败而非放宽验证。先前full批准沿用，新版已完成不冒称旧版完成。selection hold无质量断言/不更新论文。
