# MuSiQue Random低阈值补测与保护口径检查

baseline03eae3ae01c511f7e609a27cefa0c8b5f5f6c51d。用户要求继续低于.01补测，已有直接full授权适用，跳过1/10/100。workers8，单数据集，loopback Qwen固定prompt/temp0/max2000/thinkingfalse。仅关闭保护(0/0)的阈值诊断，不改变正式Dense.009/Random.2或主策略5/5。

网格降序.003/.001/.0003/.0001/.00003/.00001，每个full1000，首个相对同Random tau0 F1损失<2%即停止；不是根据QA选正式参数。最多6000初次QA+6000受限一次格式恢复，成功同payload复用，零SEF新请求（核验同checkpoint/index/runtime指纹缓存）。owner sef-random-low-threshold-full-01；19/20冻结副本，无覆盖历史结果；网格耗尽如实无折中点。便宜plan、AST检查通过。

## 各表是否须重新full

- 训练表：classifier pair validation，不涉及候选保护，不重跑。
- 主表：DCF已5+5三集full、Native5未过滤无需保护；外部Cat/Prop独立条件不重跑。
- DCD候选表：过滤前池不变，从当前冻结候选离线重算即可，无QA。
- 资源表：六行已保护策略full，分母未过滤，不再重跑。
- 六组消融：NativeSEF/DCDSEF/Random5+5与Native-xN已完成保护策略full；Native20/DCD-All未过滤，保护不适用。
- stats：系统DCF5+5vsNative5，另NativeSEF保护前5vsNative-xN，各自数据已齐，已计算；第二组不是DCF匹配xD。若作者需要完整DCF等数量Native或DCDprefix的新xD基线，需要追加full，目前表里没有这种结论。
- 阈值表：目前所有行明确保护0/0诊断，不能当5/5部署策略敏感性。若论文要求敏感性同主策略，须重新从新保护policy生成各tau选集/QA；可缓存概率及相同prompt响应，但不能只换caption。不是其它六表都要再跑。

本轮未自动追加保护敏感性整套或DCF-xD新对照，避免扩大用户尚未指定的设计；不修改论文现有诊断行直到获得新结果。
