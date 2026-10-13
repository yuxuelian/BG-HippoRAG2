# 固定请求输出复现诊断

用户要求继续定位答案回归。范围：3道已定位生成差异的题，固定其原始有序context、system/user prompt、temperature0、max_tokens2000、thinking=false，不读取Gold进行运行，不改模型或服务器。

基线9eedcd06c29df813d661e44e270ef6babc34683f。既有同题参考答案仅用于事后与原结果对照，不选择最好答案。

只读发现：9999是容量感知代理，路由到12030(cuda0容量6)/12031(cuda1容量3)，模型名/只读权重目录相同，但GPU硬件、max_num_seqs/cudagraph配置不同，均TRITON_ATTN/int4_per_token_head KV。需通过直接localhost后端请求检验，不能仅从代理/models确认真实执行节点。

实验：每题每路由3次串行+5次并发，三路由9999/12030/12031，共3*3*8=72次本机QA调用。只构造与原请求相同payload，记录payload hash、原始响应、时间、usage、finish_reason、system_fingerprint（若提供）。一次请求失败就停止该路由，不自动重试。

这不是新RAG候选效果实验，而是已失败门禁的受控可重复性诊断；不改变数据量/评测条件去规避失败，不替代smoke100/full，不为论文添实验结果。脚本输出只在本实验所属目录，成功每call原子写，恢复只跳过相同hash成功文件。
