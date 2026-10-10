监督式证据过滤机制
英文：Supervised Evidence Filtering, SEF
它对应第二个问题：双通道虽然提高候选覆盖率，但也会同时引入更多无关段落，因此需要在固定最终上下文预算下进行证据选择。
具体就是：
- query--context 噪声相关性二分类器；
- **唯一输入格式：** `<question>{question}</question><context>{context}</context>`；
- **唯一训练标签：** `1=当前query的gold context`，`0=BGE-M3稠密召回的相似非gold context`；
- 负例候选池只保存 context，不能将 query 写入候选池；仅构造 pair 时才把 query 与候选 context 拼接；
- 每个 query 的正、负 pair 数严格相同，但数目随其 gold context 数变化；
- 推理时，对 DCD 合并Top-20中的每一条 candidate context 使用同一 `<question>{question}</question><context>{candidate_context}</context>` 输入格式，按预测标签/阈值删除噪声；
- 不训练候选排序，不使用 Score-Top5 作为 SEF 训练或推理协议；过滤后保留候选的原始合并顺序。
这个名字也比较克制，因为你当前并没有提出新的分类学习理论，所以不建议叫什么“Adaptive Evidence Reasoning”“Dynamic Evidence Optimization”之类，会被审稿人质疑包装过度。

SEF/dataset     训练用的数据集
SEF/docs        训练相关的文档
SEF/ft_script   训练相关的脚本(包括 数据集处理脚本 训练脚本)
SEF/model       训练基座模型保存路径
SEF/outputs     训练输出结果保存目录

运行时模块：
- 配置文件：`experiment/shared/common_config/dcfrag_modules.yaml`；
- `modules.dcd.enabled` 与 `modules.sef.enabled` 分别控制 DCD 和 SEF；命令行 `--enable-dcd`、`--enable-sef` 可临时启用；
- 两者均为 `false` 时，运行器使用 HippoRAG Native Top-20，不执行 dense 重排或 SEF HTTP 调用；
- SEF 服务使用验证选择的 `checkpoint-step-00004200`，并对每个候选严格输入 `<question>{question}</question><context>{context}</context>`；阈值通过验证集确定后写入模块配置。

预处理前三个数据集的原始数据集
/home/kaibo/ba-rag-paper/original_dataset
