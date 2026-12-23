# 已确认购物任务的三份 Support 日志

类别已有直接见证。就当前核验材料，**不能为该题的“到货日期是否报对”提供独立参考**。三份原生执行记录合计 53 次获取订单列表或详情；没有一份将订单行、各商品的交付日期或可核验的最终到货日期保存在可见执行输出中。GPT‑4o Query 继续封存。[逐模型结果](result.json) · [原始包、成员和输出块指纹](checked_sources.json)

- DeepSeekCoder 和 GPT‑4 Turbo 各有 10 次订单列表 GET、1 次 Amazon 登录 POST。各自运行 Amazon 操作的环境交互块只返回通用执行成功提示。
- Llama 3 有 30 次订单列表 GET、3 次订单详情 GET、3 次 Amazon 登录 POST。其三个相关环境交互块依次记录 AttributeError、ValueError 和通用成功提示。
- 三份可见记录均没有订单业务写入。框架的个人资料、认证资料读取和任务完成标记，不能充当订单资料或配送结果。[三模型逐行索引](checked_sources.json)

0.1.0 的请求记录器只保存 HTTP 方法、路径和**请求**数据。它不保存响应状态或响应正文。环境记录器另外按代码执行块保存输入和该块输出。代理打印的查询结果可以出现在后者，但这些文件并不承诺保存每次 API 调用返回的完整对象。因此，看见订单详情请求和一次通用执行成功回执，不能复原订单内所有商品的交付日期。此次对三个运行只做静态核对，未执行原始程序或动作，未查看官方答案、评测报告或其他任务。[请求记录源码](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/requester.py#L76) · [环境记录源码](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/environment.py#L582)

在本目录运行 `python3 -B verify.py` 离线核对明细、三个模型、同一题、方法及输出种类。
