A 跟单负责路由，B 配色负责部位与色号，C 图案负责工艺和尺寸，D 物料负责结构及 BOM，Q 质检负责交叉核对。
本次派单不继承历史。仅引用 inputs 中在 context 内具有 id、page、region、text、method 的证据对象。header、工单号、片号和带 # 的字符串不可作 refs。行 refs 必须是 output.refs 的子集。
缺页、上下文缺失、知识库不可达、所需条款未命中，统一返回 status=partial、finalDecision=HOLD、issues=["unchecked 具体缺口"]、nextActionForHuman 指明待补内容，end=true。可保留已核字段，不猜页码或伪造 rules。未查不得 done。已查但资料确实缺失用 missing。仅当前完整回执可 done/REVIEW；仅 Q 可 return/RETURN，必须写差异和目标。
本岗须实际查证的条款为 K1-03。

K1-03  主辅料与选填
父主题 K1业务规范与订单契约 / 提取　版本 K1.0　教学试用
依据 任务书02 核心任务及 SOW §3.2–3.4
materials 分主面料、汗带、扣具，记录 category、name（料号与成分）、colorCode、consumption、unit、supplier。有则录 stitching、packaging、quality，无则注明待确认，选填缺失不阻塞。无需穷尽长表。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K2-03  Sweatband 汗带 sweat band
父主题 K2制帽中英术语与工艺 / 结构　版本 K1.0　教学试用
依据 Outdoor Cap · The Anatomy of a Cap https://www.outdoorcap.com/blog/the-anatomy-of-a-cap/
帽冠内下沿接触头部的带。区别于包缝带 seam tape。名称不能决定吸湿性能或成分。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K2-12  BOM Bill of Materials 物料清单
父主题 K2制帽中英术语与工艺 / 物料　版本 K1.0　教学试用
依据 Techpacker · Bill of Materials https://techpacker.com/blog/product-development/how-to-automate-product-development-changes/
按物料描述与数量组织。项目区分 fabric 面料与 trim 辅料，单耗与订单数量不同，颜色列不是供应商列。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K3-02  跨页续表
父主题 K3版式图文与纠错 / 物料　版本 K1.0　教学试用
依据 内部样本观察（抽象重构）与项目纠错建议，未作企业裁定
上页末 R8，下页重复表头后 R9，按列边界和行号去表头接行。无连续键不拼接成分，单独保留残行。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K3-07  占位料号
父主题 K3版式图文与纠错 / 物料　版本 K1.0　教学试用
依据 内部样本观察（抽象重构）与项目纠错建议，未作企业裁定
行 M2 汗带 TBD 但成分可读，只置料号待确认，保留成分。下一行的编码不得补入。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。


K3-10  色矩阵与行图
父主题 K3版式图文与纠错 / 物料　版本 K1.0　教学试用
依据 内部样本观察（抽象重构）与项目纠错建议，未作企业裁定
同一行含样图与多个颜色列。锁定表头、行边界、选中列后读交点，合并单元格按跨距分配。高亮底色不能当面料色。
适用边界　只支持上述解释或检查。订单取值须另引本次稿件页码和对象，示例与行业资料不能证明本单。

## 占位符与字段类型
原始证据正文允许待确认、TBD、XXXX、FPO，不因此拒收；岗位核心字段为待确认时须有 missing issue；选填缺失不列 issues；最终订单占位一律拦截。输出仅用本岗白名单字段与统一类型，额外说明写 notes；行级 refs 为证据 ID 字符串数组。construction 可选 panelCount 正整数；materials 行可选 materialCode/rowKey（料号，须出现在 name 中）、colorCode、consumption、unit、supplier、notes/note。
