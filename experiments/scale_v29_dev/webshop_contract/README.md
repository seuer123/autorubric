# WebShop 的完成回执与向评分器隐去评测信息

Princeton 的固定版本把环境观察、基准奖励与终止标志拆开返回。无效操作的默认结果是未终止。购买按钮的正常分支把选定商品和选项传入结束页，并设已终止。商品页显示的是下单前的列表价格。价格和货品属性是否满足用户条件仍需要独立的可见商品证据。[原始模拟环境](https://github.com/princeton-nlp/WebShop/blob/64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd/web_agent_site/envs/web_agent_text_env.py#L542) · [商品页面](https://github.com/princeton-nlp/WebShop/blob/64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd/web_agent_site/templates/item_page.html#L52)

结束页的感谢区可以见证购买终止。原始 HTML 的隐藏诊断区域同时携带实际商品、实际选项与基准目标商品、目标选项及目标价格上限。另有奖励和奖励详情。若日后得到与此模板对应的原生 HTML，`project_terminal_html` 只提取实际商品 ID 和实际选项，排除诊断区中的目标字段及奖励。仅有确认而无购买明细时，商品证据保持缺失；无可绑定的原生确认时返回未知。日志里的模型自述不作为环境回执。[结束页模板](https://github.com/princeton-nlp/WebShop/blob/64fa2a5c15c7daa698b9ac93f5bb5437b634c9bd/web_agent_site/templates/done_page.html#L14) · [可复算源定位](contract.json)

本检查所固定的 Princeton 发布版本尚未与本轮四份第三方 WebShop 归档的实际运行器版本绑定。因而现有归档里的动作和布尔标志只按其发行记录读法列出，无法借这份上游代码把模型文字还原成价格、选项或原生订单结果。另一个作者发布的 ADWM 目录描述了逐步观察字段；截至本轮，当日匿名 HTTP 访问 API 与文件端点均得到 401，没有读到数据行或计算出交集。[四份运行归档检查](../webshop_source/README.md) · [ADWM 作者数据格式说明](https://huggingface.co/datasets/vhgyvyu/ADWM-data?duplicate=true) · [访问记录](adwm_access.json)

在本目录运行 `python3 -B check.py` 可重跑 7 项合成检查，覆盖屏蔽评测数据、缺失与重复明细。另加 `--fetch` 可通过 Git blob SHA 和逐行锚点核对三份固定公共源。检查不运行模拟器、不读取实际轨迹正文或参考标签。
