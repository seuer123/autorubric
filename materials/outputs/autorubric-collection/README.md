# AutoRubric Qwen + Llama 4 + Gemini 3.1 Flash-Lite 全量轨迹采集

从这个目录运行命令。先读[服务器手册](trajectory_pipeline/README.md)和[提示词](PROMPTS.md)，按任务类型准备一次运行所需的环境。

```sh
python3 -B -m trajectory_pipeline plan
python3 -B -m unittest -v trajectory_pipeline.test_pipeline
```

- [工具调用](trajectory_pipeline/tau.md) · 165 题
- [代码修复](trajectory_pipeline/coding.md) · 500 题
- [网页操作](trajectory_pipeline/web.md) · 812 题

负责人分配模型别名和分片。工作机使用同一份 [experiment.json](trajectory_pipeline/experiment.json)，只在本机复制并编辑 [worker.example.json](trajectory_pipeline/worker.example.json)。先采 1 条检查，再批量执行。回传运行输出目录。

## 分配给服务器同学的模型

先确认已有的本地模型、显卡数量和可用 API，再统一配置本批次。每位同学只需运行分给自己的别名和分片。

- 本地候选包括 q35_35b、q35_122b、q38_flash_next、q4_35b、llama4_scout。
- 本地测试使用 q38_27b。工具任务还需要本地顾客模拟器 simulator。
- 远程测试使用 gemini 对应 gemini-3.1-flash-lite。额外接口 extra_api 默认停用，等服务器同学确认资源后再配置。

[模型分工及新增接口步骤](trajectory_pipeline/README.md)
