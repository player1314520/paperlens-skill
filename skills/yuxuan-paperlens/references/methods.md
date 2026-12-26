# 公开方法、原始出处和取舍

以下链接定位到方法说明或具体案例。它们用于决定先做什么检验，不能作为待查论文存在问题的证据。取证时要另行引用该论文的原件。访问与版本核对日期为 2026-12-26。

## 调查者和方法团队

| 直接来源 | 读到的做法及在本工具里的限制 |
| --- | --- |
| [Data Colada 98 · 原始表格与格式分组](https://datacolada.org/98) | 对照基线与增量的形态，再按原工作簿的字体差异分组复查。样式变化本身也可能由合并导出造成。 |
| [Data Colada 109 · 行序与公式链](https://datacolada.org/109) 和 [微软的 Calculation Chain 说明](https://learn.microsoft.com/en-us/office/open-xml/spreadsheet/working-with-the-calculation-chain) | 检查异常行是否同时出现在另一份结构记录中。计算链记录最近一次计算顺序，无法单凭它重建完整编辑历史。 |
| [Elisabeth Bik · 镜像及跨版本核查](https://scienceintegritydigest.com/2026/12/13/no-image-manipulation-according-to-the-university-of-british-columbia/) 和 [跨文图片与研究设计复核](https://scienceintegritydigest.com/2026/06/18/covid-19-vaccine-induced-eye-damage-reused-images-impossible-demographics-and-an-incomplete-ethics-approval-number/) | 先定位相似区域，追至原图和不同版本，区分图注、作者回复与正式处理。这里借鉴核查路径，不采纳个案归责。 |
| [美国 ORI · Forensic Tools](https://ori.hhs.gov/forensic-tools) | 用颜色叠加和可回放的处理步骤呈现差异。保存变换、原图框、关键点与残差。 |
| [Blacklight · 扫描方法与案例](https://blacklight.science/posts/papers-report-rng-data/) 和 [候选序列与其他种子的对照](https://blacklight.science/posts/papers-report-rng-data/recipes/Ns41586-021-03200-3/) | 追到源表后检查顺序和参数。将合法模拟、作图抖动、缺失值插补分别核实。脚本只筛有限的 NumPy 候选。 |
| [Metascience Observatory · 筛查与误报](https://metascienceobservatory.org/scaling-forensic-metascience/findings) | 统计所有比较，保留需人工复核的信号。未估算本工具的全库误报率，不能借用其他扫描器的准确率。 |
| [Kapoor 与 Narayanan · ML 数据泄漏研究](https://reproducible.cs.princeton.edu/) 和 [论文](https://arxiv.org/abs/2207.07048) | 对成绩过高的问题，沿数据划分、特征构造与评测代码做独立实验，比较消除泄漏前后差异。 |
| [Problematic Paper Screener](https://dbrech.irit.fr/pls/apex/f?p=9999:1) | 可疑改写术语可用于定位来源和同类文本。文本特征本身不判论文工厂。 |
| [Crossref · Retraction Watch 数据字段](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/) | 原文、更新和通知可能有不同 DOI。两边的关联字段都查，最后读出版方通知。 |
| [Center for Open Science · 预注册](https://www.cos.io/initiatives/prereg) 与 [TOP Guidelines](https://www.cos.io/initiatives/top-guidelines) | 区分探索与确认。将同数据同计算流程的重现、独立对照和新样本重复研究分开。 |
| [Project TIER · Protocol 4.0](https://www.projecttier.org/tier-protocol/protocol-4-0/) | 按输入、变换、脚本和输出整理。缺少重跑授权或原件时，明确交付只能核验哪些环节。 |

## 仓库与技能

逐一读取下列文件，并用指定提交再次比对文件内容标识。链接固定到当时检查的行段。中文项目中使用了博主名称的，多为社区独立实现，不能据此称为博主官方项目或引用博主本人观点。

| 固定版本 | 查阅重点 | 采用方式或保留意见 |
| --- | --- | --- |
| [geng-academic-fraud-detector](https://github.com/wooly99/geng-academic-fraud-detector/blob/9ec35200ed07a6c2ad8f7e2d055395b6857b9bb0/SKILL.md#L25-L29) | 旋转、裁剪、共享对照 | 记录几何变换，核对同一对照是否披露。此处引用的是独立开发者的 Skill。 |
| [papercheck](https://github.com/adu2077/papercheck/blob/02049fdbd31645b4d12ac74ab40d329ae04d53a6/SKILL.md#L38-L40) | 候选图与误报判断 | 先看并排图和叠加图，再查坐标轴、周期纹理及文字。 |
| [Paper Image Audit](https://github.com/cyf08/paper-image-audit-skill/blob/8412ef0d50c1dcbd58ed4d9d79e04f074482aa4f/paper-image-audit-skill/SKILL.md#L61-L80) | 按图注定位和跨图范围 | 回到全图与原页，标注图框、图注和面板对应。 |
| [GengScan](https://github.com/xntj-ai/gengscan/blob/313e0d101bc494b44bf6cb9834760b36eeaf287c/SKILL.md#L27-L35) | 重复块、恒差、曲线辅助列 | 将同一源列牵出的多次匹配连成一组，优先复核来源。 |
| [PaperConan](https://github.com/zixixr/paperconan/blob/8d116455b23e858651250d8ed23ba41c1a87ab0d/docs/reports.md#L5-L16) | 分离原始信号和复核结果 | 复核要给出支持位置和反例试验，允许把命中转成已排除。 |
| [paper-forensics](https://github.com/yhn277/paper-forensics/blob/b64be43b83f1c63ad2e79b14f2fe0659a1f1804c/SKILL.md#L18-L28) | 预期附件清单、缺失项与独立盲测 | 先列应有原件再查实得，合成控制与公开案例回放分别记录。 |
| [AcademicIntegrityHunter](https://github.com/NeoSpecies/AcademicIntegrityHunter/blob/e04018315c29657d2f50bb4039a4e20ca941fb52/README.md#L26-L40) | 末位数字筛查 | 只把末位假设当作待检验问题。仪器精度、取整和分布未知时，不假设末位均匀。 |
| [rngdetect](https://github.com/The-Metascience-Observatory/metascience-observatory-rng-detector/blob/ad71c5008c444bdaad8ffd3abb60c087608e7f7c/README.md#L8-L16) | 序列匹配与总体误报 | 记录发生器族、种子、偏移、参数估计、留出误差与搜索总数，不沿用上游阈值或概率。 |
| [paper-audit](https://github.com/ROMA-AI-Lab/paper-audit/blob/f5c3c4cfb1b8122b950521ff204fb9fe1cdb3c3f/README.md#L95-L108) | 仿射曲线、图表与引用交叉检查 | 用源图坐标及残差反演条件，另追原始文件和版本。 |
| [ValiRef](https://github.com/Gianthard-cyh/ValiRef/blob/e04e7b45a0c0a55a59320b31994a80f5b87cde18/README.md#L36-L54) | 多处元数据核对 | 候选记录只解决身份匹配，正文是否支持主张另查。 |
| [scrutiny](https://github.com/lhdjung/scrutiny/blob/0cbd37fe6bd71050dae2e0febb15ce649206fb63/README.md#L20-L52) | 一致性检查的输入前提 | 先确认量表类型、汇总和显示精度，再决定有没有可用的统计约束。 |
| [PubBug](https://github.com/dnncha/pubbug/blob/c371686502cea9108bd942f3a5813a4c56dcb1c5/README.md#L3-L16) | 逐条结果跟随版本修订 | 用编号保存原主张与处置意见。版本变化后重新核验。 |
| [Forensic Metascience AI Toolkit](https://github.com/The-Metascience-Observatory/forensic-metascience-ai-toolkit/blob/216e183d1a565d142405bf3f425bbe3188e1731b/LICENSE#L3-L42) | 许可与规模边界 | 单独核查了许可证的非商业使用与规模条件。未集成或分发其程序、提示词和评测语料。 |

## 授权与复用

本项目的代码和合成数据独立编写。以上项目均为方法参考或供读者自行评估的工具，发布包不复制它们的实现、样例、提示词或图像。不要把 GitHub 上可见的代码一概当成有再分发授权的开源代码。外部依赖与工具需按各自版本、用途和授权条件单独判断，特别注意未列出许可、非商业、数量上限和双重授权。
