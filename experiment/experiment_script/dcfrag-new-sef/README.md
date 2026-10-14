# 新SEF实验脚本副本

来源experiment/experiment_script/dcfrag，原文件保持不变。复制56个Python文件：所有编号入口（01—16、21—38，含DCD-All/完整2×2、Native对照、SEF Dense/Random、阈值、匹配数量、统计）及其本地辅助依赖。完整复制避免只按文件名含sef而漏掉wrapper/score/parser/runner支持。COPY_MANIFEST.json登记复制时hash和角色；没有复制缓存/日志/结果。

## 已确定的ModernBERT选择

configs/selected_sef_models.yaml：Dense step3360 tau.006，Random step4200 tau.078。每组训练6轮5064步完成，19个checkpoint均由保存的6000条验证概率重新核验；best权重hash等于所选checkpoint。总体gold召回>=98%、各数据集/hop子组>=95%，在此约束下最大化弱负例删除率。

这里只准备后续实验，**没有启动RAG/QA或切换现有部署**。既有训练已经完成，不再运行模型选模推理。

## 重要：副本不是已经适配好的执行队列

为了忠实复制并保留历史代码，副本仍有旧输出根、原目录硬编码导入、旧checkpoint/阈值与历史QA复用绑定。新selected_sef_models.yaml是声明文件，旧脚本不会自动消费。SOURCE_README.md只作历史参考。

**不要直接执行复制入口**，后续必须先完成：

1. 将脚本导入/子进程入口改为本目录副本（不能自动退回原dcfrag）。
2. 为每个实验建立experiment/organized/<name>/独立输出归属，原候选/索引只读；不能写入历史结果目录。
3. 实现ModernBERT2048独立推理服务；旧BERT服务默认512，不能只换checkpoint不改长度/注意力与请求身份。
4. Dense/Random分别使用所选阈值.006/.078，不沿用旧.2；tokenizer重新审计runtime长度，明确超长处理。
5. 禁止复用旧SEF分数/旧QA答案当新SEF结果；若只重过滤可只读复用同一候选，DCD-All为同池基线。
6. 配置现场QA模型/双GPU路由和thinking=false，执行固定前缀1/10/100审计后申请full。时延不属于本论文必测项。

除非明确只作纯候选DCD检索重放，不因为名字DCD-All而略过这份绑定审查。此副本包含全部相关依赖，后续按本README分阶段改造，不能把复制完成说成实验完成。
