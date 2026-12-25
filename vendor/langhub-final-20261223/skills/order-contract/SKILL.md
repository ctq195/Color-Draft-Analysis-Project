---
name: order-contract
description: 用于制帽彩稿订单契约，由订单质检员在收到授权的订单草案时调用。只读预检，不执行提交。
---
# 订单契约
阅读 references/guide.md 的证据协议与规则。scripts/order.schema.json 供核对下游字段路径。核对本次输入的任务、版本、对象、区域。未收到正文时报告 unchecked。

按选组映射单行，保留所有图案与原证据。用 order.schema.json 验结构，再按 verify.py 复算日期、金额、单位、审批和人工确认。返回错误路径或预检结果，禁止替人勾选、导入或签批。

参照 sample.json 的完整订单结构，不照抄示例值。在本目录运行 python scripts/verify.py sample.json，再换成本次同结构输入。订单检查需 Python jsonschema。
另运行 python scripts/verify.py "81,28 mm" "1 1/4 in" 复算宽高，预期 3.2 与 1.25，须审批。
报错时指出对象与缺项，禁止编造通过。无代码执行能力则明确未运行，转本地校验。
输出字段白名单、类型与占位符分层以 scripts/verify.py 预检为准；额外说明只写 notes。
