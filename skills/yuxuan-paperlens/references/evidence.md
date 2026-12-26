# 证据包交接

## 目录之间的关系

保留只读原件目录、研究者编写的计划、各轮独立输出与交接压缩包。每次运行写入新目录。先检查 `inputs.json` 与 `ledger.json` 中的文件摘要和覆盖状态。未覆盖的表格、图像、缺失代码、扫描页、取证容量上限、外网失败和来源冲突都要进入报告。

| 文件 | 复核用途 |
| --- | --- |
| index.html | 离线查看线索、图像叠加、配对差异、替代解释与下一步 |
| inputs.json、plan.json | 原件相对路径、长度、摘要、排除项、声明条件、版本与来源 |
| ledger.json、anchors.json、code.json | 证据编号、已做检查、未覆盖项、来源候选以及源码行号 |
| tables.json、images.json、figures/ | 工作簿结构、拟合与留出误差、同源组、匹配点、矩阵和叠加图 |
| vectors/、versions/、splits/ | 原页对象、坐标和逐点残差、两版文字差异、实体交叉的位置 |
| replay/、training/ | 种子和条件、配对误差、敏感性试验、替代模型预测与对照结果 |
| review-template.json、review.json | 可填写的复核表以及实际关联的复核意见 |
| environment.json、reproduce.txt | 解释器、库版本、脚本摘要与再运行方法 |
| manifest.json、压缩包旁的 .sha256 | 包内文件清单和交接压缩包整体摘要 |

未启用的专项不会生成相应目录。输入原件和脚本正文不自动打进 internal.zip。要实现独立重跑，另交代有权获取的原始链接、版本、脚本版本和计划。自写的额外实验放入专门的复现资料目录，封包前按权限另交付。只交哈希不能重现研究。

## 从候选到复核结论

1. 将初筛产物中的 `review-template.json` 复制到原件和证据目录之外，命名为 `review.json`。不要改动三个 sha256 字段。写入 summary，说明对象与最强事实、覆盖边界及谁进行了复核。只保留确实复核过的 items，未填项目将保留初筛状态。
2. 每个条目需写 status、basis、countertest、limit。basis 必须有原件定位和定量依据。countertest 写实际尝试的反向解释和结果。未能试验时明确记录缺少什么。limit 写它影响哪一条论断、不能支持什么、最需要的下一份材料。复核意见是审阅者提供的陈述，程序只检查字段和关联，不能证明内容真实。
3. status 只允许 open（待补证）、excluded（已排除）、difference（已核实的具体差异）、conditional（条件冲突）。正式处理以出版方或有权机构原文另列。没有“造假概率”一栏。
4. 执行下列命令。若输入、计划或台账已有变化，旧意见不会自动套用。不同系统的浮点差异也可能改变结果，必须重新打开实际证据。

```sh
python paperlens.py audit inputs reviewed --plan plan.json --review review.json
python paperlens.py verify reviewed --inputs inputs
python paperlens.py bundle reviewed internal.zip
```

如第一次没有用计划，复核时用第一轮输出中的 `plan.json`。verify 不带 --inputs 仅核包内文件。单看清单无法证明来源真实或排除全包连同清单一起被替换。保留独立交接的 ZIP 摘要和原始出处。

## 最小披露

交付给授权复查人前，先识别表格中的个人信息、文件名、路径、图像元数据、编号、公式中的外部地址、源码片段和版权限制。图像证据可能仍含原片。包内网页不加载外部脚本。需要向外说明时，另作去标识摘要，按材料许可只引用必要范围。不要擅自公开工作包、数据集或联系被审查者。补证请求可聚焦于一份文件，例如“请提供图 2B 对应的推理输入摘要、噪声设置及导图脚本版本，以区分导图差异和推理条件变化”。
