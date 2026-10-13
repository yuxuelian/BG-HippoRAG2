# 在线成本分阶段测量

只补本项目Native Top5/Top20、DCD-All、DCD+Dense-SEF的在线阶段成本。外部CatRAG/PropRAG不参与。

## 脚本

- scripts/run_online_cost.py：在线嵌入→事实筛选/PPR→可选Dense重排→可选SEF→QA；缓存关闭，显式禁用thinking；单数据集一个共享只读HippoRAG、5个完整query worker。query局部DSPy状态及LLM调用账本，不复制索引，不加整题锁。
- scripts/score_online_cost.py：运行关闭后才读取Gold，计算EM/F1、Recall1/2/5、coverage5、full support5、最终E-R/FCR、请求调用/token/延迟、失败/重复/fallback/实际并发峰值，登记项目metrics register。
- scripts/sef_inference_service.py：已有SEF服务实现的本地副本，懒加载、120秒闲置卸载、100ms/10请求动态批处理。测量客户端不加载模型。
- configs/protocol.json：冻结本机模型端点、训练2520步SEF、阈值.2。runtime只传id/question；shared runtime里的非Gold contexts不传给检索/生成。

## 运行（只从本目录执行副本）

仓库根目录，Python环境dcf-rag：

```bash
PYTHONPATH=src /home/kaibo/miniconda3/envs/dcf-rag/bin/python \
  experiment/organized/online-cost-measurement/scripts/run_online_cost.py \
  --dataset hotpotqa --arm dcd-all --limit 1 --workers 5 --run-id <unique-run>
PYTHONPATH=src /home/kaibo/miniconda3/envs/dcf-rag/bin/python \
  experiment/organized/online-cost-measurement/scripts/score_online_cost.py \
  --dataset hotpotqa --arm dcd-all --limit 1 --run-id <same-run>
```

输出只在所属results/<run>/<arm>/<dataset>下，每题成功立即原子写items/<id>.json，恢复从头扫描，仅跳过相同fingerprint的成功文件。单次自动请求重试最多一次，仅用于事实响应解析失败且保持原prompt；所有尝试保留时间/usage。失败停止生产新任务，已在途任务收尾。Gold绝不进入运行时。

## 当前状态与限制

源码冻结03fb06e。Hotpot四臂各1题和10题已有真实输出；smoke10的Native Top20 F1比既有同题参考低.10，暂停100题。详细见AUDIT.md，不把未执行100/full说成已完成。

当前数据只用于诊断，不填论文效率表：SEF首题含模型冷加载，其他请求为热态；中途shell超时导致SEF10题运行重启、未完成请求重新执行。成功文件仍唯一，但中断请求成本不能当完整账本。后续稳态测量须新设计，warmup单独记录或服务响应报告冷加载标记，不允许事后静默删除首题。请求计时包含共享服务排队，不是独占GPU。初始化索引不计请求耗时，embedding逐题计入检索时间。

未运行全部数据集或全量；全量需要100题审计后明确批准。只能将同一冻结配置且协议成功的prefix继续到后续规模；脚本修复须新源码冻结并从同一首题重启门禁。
