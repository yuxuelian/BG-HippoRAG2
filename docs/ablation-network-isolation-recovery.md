# ABL02单次外部断连隔离（operational repair）

用户要求定位即修复恢复。Rollback1858a39，tag baseline-before-abl02-network-isolation-20261017。
当前Hotpot C001旧169＋v2340=509成功，1题5a88d7875542993b751ca876的DeepSeek transport RemoteProtocolError。504全局预留503responded+1started，未知请求可能计费，不重发。

修复仅runner故障处理：PlannerUnavailable隔离单条外部分解transport/HTTP异常及已sent但未完成cache，记录uncertain（计cap），本题失败并继续；4组复用同一未知标记而不发送。现有started记录保留原样，只读识别为不可重发。未知请求不猜测内容、不伪造answer/fallback。连续两批全失败仍停止防系统故障，身份/预算/索引错误仍停止。

未改模型/DSRR引擎/prompt/budget/数据/检索/评测；保留509成功，首次恢复扫描canonical并只执行未成功项。v2contract不覆盖，新执行源码身份记录operational-migrations；原schema及semantic字段严格一致，runtime runner+engine hash显式授权。原历史1200和v22000异质provenance继续标明，无严格配对质量宣称。

外部已504次预留（含1未知），后续最多2496次新增，总3000硬限；单题一次分解，无自动retry/review/repair。5workers一个dataset共享索引，3datasets串行，4组full直接授权沿用，failures单列+固定1000分母，不将部分成功称1000完成。selection hold，未有新质量证明，不更新论文。
