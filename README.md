# NovaCrest 帽子彩稿复核台

课堂内部版。已跑通本地解析、复核与教学平台导入。上游未部署到 LangHub。只在可信单机运行，勿公开端口、原稿、模型缓存或订单库。

[中文技术说明与文件树](中文技术说明与文件树.md) · 技术栈与版本、文件职责、解析流程、字段映射、接口、测试和故障排查。

## 运行与演示

Windows PowerShell 在本目录执行 `.\start.ps1`，打开 http://127.0.0.1:8732 。首次使用 Python 3.12，依赖见 requirements.txt。本机已有项目内虚拟环境、Ollama 及 2B / 4B 权重。关闭终端会停止网页服务。启动脚本按 11549 端口判断项目模型服务是否已启动。模型不可用时页面会提示并保留基础结果。

1. 选择上级彩稿目录的双配色渔夫帽或通勤帽。确认解析页，长文档可自选。默认只运行结构与按需 OCR，模型菜单可选择 2B 或 4B。
2. 点字段查看来源，在配色页点击所需分组填入目标颜色。切组后重新核对，导出每次只生成一行。尺寸带单位输入，模糊数据保留待确认。在主面料下点击同行图片展开原图，左侧同步高亮。也可直接点击左侧彩稿中的图片。以 12 页 All Days 第 3 页为例，可核对 Contrast 1 与 P0210。
3. 核对 Logo 的方向、工艺、冲突与报警。商务示例仅限课堂。填写后勾选复核并锁定。留痕页保留解析值、模型返回和修改版本。
4. 下载或复制 JSON，在[课堂生产平台](https://www.langhub.cn/light-systems/ls-cd4069b56dc49f9dba94c0f8e07a4ce0/)的 AI 彩稿接入中先校验，再导入并校验。打开订单打印工艺单，回填实际状态、批次号和订单号。待复核草稿不能下发生产。

审核中需要更换页码或模型时，点顶部“重新解析”。无需再次上传 PDF。默认更新当前待复核任务，也可选择“新建任务”单独保存。

## 图片与字段复核

右侧分为款式结构、配色、Logo、材料、包装质检、订单交接。图片可展开核对、改分类并保存。未能归类的图片在款式结构下折叠展示。品牌标识候选和工艺局部截图不自动作为生产图案导出。按实际需要选中相关页面，解析只使用当前稿件。

运行 `.venv\Scripts\python -m unittest test_layout` 可从零生成临时测试 PDF，检查调换表头顺序、分页、不同图文位置、中英文字段及无关编号干扰。另含模型误配与真实分歧的回归测试。该组测试不依赖同级彩稿目录。

## 验收记录

- 去重后 17 份共 115 页完成原生解析遍历。见 .local/corpus.json，仅代表能读完。
- 学生版两份实际订单为 PO-20261219-005 和 PO-20261219-006。均为待复核，商务值虚构。见 .local/005-draft.png 与 .local/006-draft.png。首张复导批次 99fddd0b-a078-43c9-96c2-76b72af96cc1，首建批次未取到。第二张新建批次 19b41aae-719f-4cee-b3d7-fde2db717724。回执保存在 .local/0E76E4AF.txt 和 .local/37234CBE.txt。首次实导后增加下单日期与主色角色映射，未覆盖已建单。
- 运行 `.venv\Scripts\python -m unittest test_rules` 验证九组用例。ui_test.py 用 Edge 验证真实上传、原稿定位、字段修订、锁定与恢复、小图关联，会生成本地测试记录。verify.py 是本次实测脚本，依赖原始文件排列。platform_test.py 会向教学平台实际提交，请勿作为自动回归运行。
- 两个 CPU 进程处理 1、3、5 个两页解析任务共耗时 1.03、2.02、2.98 秒，款号未串单。见 .local/concurrency.json。这是解析层测试，未验证多用户隔离及峰值资源。
- 教学平台通过浏览器导入 JSON。公开 OpenAPI 的工作区接口需要认证，当前未取得上游项目权限。须在课堂项目内核实依赖安装、运行时及网络隔离，不能从云端直接访问本机回环地址。

## 对照实验

benchmark.py 的 GOLD 在解析器之外，只用于评分。双配色渔夫帽、通勤帽、联名渔夫帽共 21 项基础字段，末份未用于首轮规则开发。按预定关键词包含判定，未覆盖完整工艺与商务信息。文件见 .local/bench-*.json。再次运行默认复用同名结果。脚本参数为 native 2b 4b。

|条件|填入|命中/填入|无原文连续证据|主色关联|总秒数|输入输出 token|
|---|---:|---:|---:|---:|---:|---:|
|原生结构|18/21|17/18|0|5/5|2.10|0|
|2B 整页|21/21|7/21|8|未测|18.26|10365|
|2B 结构辅助|21/21|19/21|0|5/5|12.72|9541|
|4B 整页|21/21|12/21|3|未测|96.56|10150|
|4B 结构辅助|21/21|19/21|0|5/5|29.48|9731|

整页逐页调用，取第一个非空返回。结构方案对前两页上方 65% 和文字候选做视觉辅助，保留原生字段，冲突提示。4B 整页首份含冷启动。模型调用均在本地，外部推理费为零，未计电费。无原文证据是风险代理指标，不等同幻觉率。匹配原文也可能放错字段。信息对象检出率、人工标注幻觉率、新人全流程计时、全量字段验收仍待独立核对。

## 实现与来源

- FastAPI、SQLite、Python 进程池运行在本机。每任务单独目录，使用版本号校验写入，超过队列限制则返回 429。仅适用于可信课堂，未做公网账号授权。原稿和记录保存在 .local/orders。PDF 对象提供页码、未旋转与旋转坐标、来源和关联。矢量路径不保证已合并为独立图案。
- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) 用于提取和渲染。AGPL 或商业授权，当前仅限本地课堂开发，交付第三方或联网发布前应落实相应源码、许可证及声明义务。OCR 实际使用 [RapidOCR](https://github.com/RapidAI/RapidOCR) 的 ONNX 模型与 OpenCV，未安装完整 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) 训练框架。
- 参考 [pdfplumber](https://github.com/jsvine/pdfplumber) 的几何表格分析、[ExtractThinker](https://github.com/enoch3712/ExtractThinker) 的结构约束、[OCRWorkbench](https://github.com/ZXLTbotsiat/OCRWorkbench) 的证据复核、[TechPack AI Builder](https://github.com/morfemartin/techpack-ai-builder) 的工艺分组。调研 [PDF.js](https://github.com/mozilla/pdf.js) 与 [Ajv](https://github.com/ajv-validator/ajv) 后采用服务端渲染和 Python jsonschema 以减少重复实现。未复制这些仓库源码。
- 交互调研参考 [Karpan](https://karpanerp.com/ai-techpack-reader)、[Axind](https://axind.com/solutions/buying-agents/)、[InfoLoom](https://www.infoloom.si/help/extract-techpack.html)、[WFX](https://www.worldfashionexchange.com/fashion-plm-software/tech-pack)，聚焦资料起草、分组复核与交接。保留各软件及模型原许可，勿将 .local、虚拟环境、样例或含原文的截图上传公共仓库。
