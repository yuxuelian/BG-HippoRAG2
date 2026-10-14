# 新SEF实验脚本副本

来源experiment/experiment_script/dcfrag，原文件保持不变。复制56个Python文件：所有编号入口（01—16、21—38，含DCD-All/完整2×2、Native对照、SEF Dense/Random、阈值、匹配数量、统计）及其本地辅助依赖。完整复制避免只按文件名含sef而漏掉wrapper/score/parser/runner支持。COPY_MANIFEST.json登记复制时hash和角色；没有复制缓存/日志/结果。

## 已确定的ModernBERT选择

configs/selected_sef_models.yaml：Dense等权训练step1742 tau.009，Random等权训练step1742 tau.569。每组等权训练6轮2532步完成，19个checkpoint均由保存的6000条验证概率重新核验；best权重hash等于所选checkpoint。总体gold召回>=98%、各数据集/hop子组>=95%，在此约束下最大化弱负例删除率。

这里只准备后续实验，**没有启动RAG/QA或切换现有部署**。既有训练已经完成，不再运行模型选模推理。

## 重要：副本不是已经适配好的执行队列

为了忠实复制并保留历史代码，副本仍有旧输出根、原目录硬编码导入、旧checkpoint/阈值与历史QA复用绑定。新selected_sef_models.yaml是声明文件，旧脚本不会自动消费。SOURCE_README.md只作历史参考。

**不要直接执行复制入口**，后续必须先完成：

1. 将脚本导入/子进程入口改为本目录副本（不能自动退回原dcfrag）。
2. 为每个实验建立experiment/experiment_results/<name>/独立输出归属，原候选/索引只读；不能写入历史结果目录。
3. ModernBERT2048推理服务为`modernbert_inference_service.py`，不复用旧BERT服务；服务拒绝超2048输入，不静默截断。
4. Dense/Random分别使用等权训练重新选择的阈值.009/.569，不沿用旧.2或正类权重2的阈值；tokenizer与runtime长度需重新审计。25_filter_sef_model_control.py已支持两组选择文件、阈值和ModernBERT服务。
5. 禁止复用旧SEF分数/旧QA答案当新SEF结果；若只重过滤可只读复用同一候选，DCD-All为同池基线。
6. 配置现场QA模型/双GPU路由和thinking=false，执行固定前缀1/10/100审计后申请full。时延不属于本论文必测项。

除非明确只作纯候选DCD检索重放，不因为名字DCD-All而略过这份绑定审查。此副本包含全部相关依赖，后续按本README分阶段改造，不能把复制完成说成实验完成。当前已完成40_dev_threshold_smoke.py的固定验证pair池1/10/100开发诊断，详见THRESHOLD_DEV_AUDIT.md；这不是实际检索候选的最终阈值验证，也不是论文主实验。不要直接执行历史03/27/33总控；正式新SEF RAG全量尚未启动。
