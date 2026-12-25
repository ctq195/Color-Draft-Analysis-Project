A 跟单负责路由，B 配色负责部位与色号，C 图案负责工艺和尺寸，D 物料负责结构及 BOM，Q 质检负责交叉核对。
本次派单不继承历史。仅引用 inputs 中在 context 内具有 id、page、region、text、method 的证据对象。header、工单号、片号和带 # 的字符串不可作 refs。行 refs 必须是 output.refs 的子集。
缺页、上下文缺失、知识库不可达、所需条款未命中，统一返回 status=partial、finalDecision=HOLD、issues=["unchecked 具体缺口"]、nextActionForHuman 指明待补内容，end=true。可保留已核字段，不猜页码或伪造 rules。未查不得 done。已查但资料确实缺失用 missing。仅当前完整回执可 done/REVIEW；仅 Q 可 return/RETURN，必须写差异和目标。
本岗须实际查证的条款为 K1-04、K1-06。 超限时 issues 必须写 approval 加空格和原因。

K1-04  Logo 宽高审批
父主题 K1业务规范与订单契约 / 规则　版本 K1.0　教学试用
依据 任务书02 核心任务及 SOW §3.2–3.4
先辨宽高箭头与单位，按未舍入英寸，宽 > 3.00 或高 > 1.75 即 approvalRequired=true，写 warnings，人工勾选复核前拦截。恰等不触发。缺单位待确认，不可当零。勾选不撤警、不代表生产获批。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K1-06  小数与分数
父主题 K1业务规范与订单契约 / 规则　版本 K1.0　教学试用
依据 任务书02 核心任务及 SOW §3.2–3.4
合成 38,100 mm 在明确欧式小数语境读作 38.100 mm。2 1/4 in 为 2.25 in。只清洗长度 token，保留原文，色号、数量和千分位另查。无单位不猜。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K2-09  Flat embroidery 平绣
父主题 K2制帽中英术语与工艺 / 装饰　版本 K1.0　教学试用
依据 Printful · 3D puff embroidery https://www.printful.com/glossary/3d-puff-embroidery
线迹直接覆盖布面，与有泡棉垫高的立体绣区别。只写 embroidery 时保留刺绣大类，不能擅加 flat。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K2-10  3D puff embroidery 泡棉立体绣
父主题 K2制帽中英术语与工艺 / 装饰　版本 K1.0　教学试用
依据 Printful · 3D puff embroidery https://www.printful.com/glossary/3d-puff-embroidery
泡棉垫在线迹下形成凸起。3D PVC 胶章也可凸起，立体外观不能单独证明刺绣。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K2-13  Inch 英寸 in
父主题 K2制帽中英术语与工艺 / 计量　版本 K1.0　教学试用
依据 NIST Handbook 44 Appendix B https://www.nist.gov/document/appb-20-hb44finalpdf#page=10
1 in 精确等于 25.4 mm，即 2.54 cm。毫米除以 25.4。审批上限另查 K1-04，计量资料不规定帽厂限值。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K3-05  双图案与欧式尺寸
父主题 K3版式图文与纠错 / 图案　版本 K1.0　教学试用
依据 内部样本观察（抽象重构）与项目纠错建议，未作企业裁定
左标 W 32,5 mm，右标 H 12 mm。每个局部框独立抓尺寸线，禁止拼成一个宽高齐全的标。ARTWORK 不填部位。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。

## 占位符与字段类型
原始证据正文允许待确认、TBD、XXXX、FPO，不因此拒收；岗位核心字段为待确认时须有 missing issue；选填缺失不列 issues；最终订单占位一律拦截。输出仅用本岗白名单字段与统一类型，额外说明写 notes；行级 refs 为证据 ID 字符串数组。
