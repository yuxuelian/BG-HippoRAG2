# NR01-r1 online协议修复
rollback b0faeea；旧NR01 Hotpot1/10完成，100途中模型虚构引用ID触发ProtocolError，未得100质量summary。原失败留存，不能视为质量下降。
修复core answer schema动态enum当前context IDs，按每次证据累积更新；不改变检索/SEF/seed/预算/模型。r1输出独立NR01-r1，同canonical首题重启，原NR01旧结果不混用。
服务兼容性：SEF checkpoint tokenizer TokenizersBackend要求transformers5环境，flagembedding5.14.1独立lazy服务；model-service4.57首试失败且未加载权重。GPU1预检4.6GB free，batch10/wait100ms/idle120，client仅HTTP。
实验所有其他设置遵NR01：初始Native15/Dense5、Native-only SEF .009 step1742，配对rescue0/rescue3初始相同；精确payload缓存仅本owner；一个dataset索引共享workers5，串行三集canonical1/10/100。新服务/配置身份、Gold隔离、初始/最终证据和调用均审计。full需另授权。
- [in_progress] schema单测/修复冻结，首题重启
- [pending] 10题审计，通过100；失败不静默绕过
