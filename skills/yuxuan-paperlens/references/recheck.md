# 一条质疑怎样经得起复查

使用 PaperLens 1.1 或更新版。以下命令从技能目录运行。先拿两页合成论文试手，所有输出目录均须为新路径。

```sh
python scripts/paperlens.py recheck-demo lesson
python scripts/paperlens.py verify lesson/reviewed --inputs lesson/inputs
python scripts/paperlens.py verify lesson/history
```

先打开 lesson/inputs/sample.pdf 看式 (7)，再看 lesson/evidence/index.html 的局部和表 1 复算。lesson/reviewed 是带参考判断的版本，lesson/history 是撤回其中一个问题的记录。不要用参考答案替代自己的复查。

## 先确认你看到的字

1. 锁定版本，保存 PDF 原件、正式页面或授权来源、取得日期和摘要。PDF 文件页序号可能与印刷页码不同，两者都写下来。预印本、勘误与最终版分开。
2. 提取文字只用于找位置。打开 PDF，放大并对照前后公式、同一字符在相邻行的写法。检查转置、负号、下标、幂、点乘、矩阵维度。扫描版另查裁边、跨栏和 OCR，把无法辨认的字符保留为未知。
3. 保存带框位置图和无批注局部。竖排、旋转、隐藏图层、字体替代或阅读器差异可能影响显示。遇到关键分歧，用第二个渲染器复读，必要时请出版方提供排版源文件。批注本身若属证据，另从原件核对。
4. 上标可见就撤回漏印这一条。用同一公式推导的估计量是否可复现、表中误差是否自洽，另给问题号。旧截图和更正依据一起保留。

示例计划可对 lesson/inputs 直接运行。若换成自己的 PDF，页码、坐标、版本、问题、录入数字和文件摘要都要按原件重填。

```json
{
  "sources": [{"file": "sample.pdf", "origin": "PaperLens 内置合成练习", "version": "1.1"}],
  "pages": [{
    "file": "sample.pdf", "page": 1,
    "box": [0.21, 0.375, 0.73, 0.535],
    "label": "式 (7) 第一个右括号",
    "question": "右上角有转置符号吗？"
  }],
  "rounding": [{
    "file": "sample.pdf", "label": "第 2 页表 1", "metric": "sse",
    "reference": ["2", "4", "-1", "3"],
    "observed": ["2.14", "3.81", "-0.94", "3.13"], "reported": "0.0860"
  }]
}
```

pages 每轮最多 60 处，page 是从 1 开始的 PDF 页序号，box 依次为显示页的左、上、右、下坐标，相对于页宽、页高归一化到 0–1，左上角为原点。每边至少 2 个 PDF 点。可选 sha256 为原 PDF 的 64 位十六进制小写摘要，建议始终填写。渲染、比例与选区内提取的文字提示在 pages/。原件不符先找出版本差异，不能删除摘要继续沿用旧定位。

## 再问差异有多大

先核对同一批样本、单位、逐项权重、训练与测试划分、方向、缺失值处理和汇总方式。区分跨折平均、先合并预测再评分、对各次试验取最优。仅当参照值可当作精确量、显示值及最后指标均为逐项就近舍入，且样本等权时使用 rounding。截断、有效数字变化、参照值也舍入或权重未知时换模型，或明确保留条件。

- 录入十进制字符串，保留原表末尾的零。每侧最多 12 位数字，最多 10000 对。以 2.14 为例，底层值可在 [2.135, 2.145]。2.140 的误差半宽只有 0.0005。
- 逐行求到精确参照值的最小、最大距离。区间跨过参照值时最小值是零。mae 取绝对距离均值，sse 取平方和，mse 取平方均值，rmse 取均方根。RMSE 比较在平方域完成。保守地把端点相接视为相容。
- 样例点值 0.0762，可取 [0.0711, 0.0815]。报告值 0.0860 对应 [0.08595, 0.08605]。只在上述条件下，舍入无法单独解释。把报告值改成 0.0800 就会相交。相交只说明这次检验不足以推翻舍入解释。
- rounding/ 保存输入、原件摘要、逐项贡献及比较区间。数字系人工抄录，需另一个人对照表头、原页和最后一位。核对方差与标准差、样本与总体分母、偏差符号与绝对值，再索取原精度逐例预测、汇总代码和运行日志。复算印刷表不能证明原实验确实运行过。

## 让改口也能复查

把最小可证伪命题作为组。一个式子在摘要、正文和图注中出现三次，可记三条证据、一组问题。不同版本、不同实验或不同正常解释要分开。给跨版本同源证据另建对照表，避免把版本数当成独立论文数。

两张表用 UTF-8 CSV，列名如下。首次状态是人工判断，不能由行数投票。同一论文同一版本中，evidence 唯一，同一组的初始状态一致。

```csv
paper,version,group,evidence,status,where,basis
sample,v1,G1,E1,missing,p.1 式(7),复制文字后未见转置
sample,v1,G1,E2,missing,p.1 式(7),右括号后可见笔画需要放大核对
sample,v1,G2,E3,conditional,p.2 表1,等权假定下舍入区间不交
```

```csv
paper,version,group,revision,before,after,where,reason
sample,v1,G1,1,missing,withdrawn,p.1 式(7),原页有转置上标故撤回漏印质疑
```

- direct 表示原文可以定位和核对某个事实，conditional 表示推论依赖需列明的条件，missing 表示缺决定性材料。withdrawn 只在更正表中使用。修订表述但状态不变，可让 before 与 after 相同并写明依据。
- 按 paper、version、group 联合归组。每组更正序号从 1 连续增加，before 必须与此前最新状态相同。重开也要留一行，写明新材料。每张表最多 20000 条、9000000 字节，内容不留首尾空格和控制字符。
- 用输出 counts.json 核对篇、版本、记录、更正和撤回数。active 仅是当前未撤回的问题组，不能当作错误数。完整 groups.json 与 events.json 会保留更正前记录，按内部材料保管。

```sh
python scripts/paperlens.py collate lesson/records.csv ledger --changes lesson/changes.csv
python scripts/paperlens.py verify ledger
python scripts/paperlens.py bundle ledger internal-history.zip
```

## 从网页继续

解压网页导出包，先看 index.html 和 README.txt。按说明把相同的 PDF 副本放进 inputs，示例用 sample.pdf，自有材料用 source.pdf。保持源文件字节不变。将以下命令中的 paperlens.py 换成实际路径，从解压目录运行。

```sh
python paperlens.py audit inputs rerun --plan plan.json
python paperlens.py verify rerun --inputs inputs
python paperlens.py collate records.csv history --changes changes.csv
python paperlens.py verify history
```

网页包内的 SHA256SUMS.txt 可校验传输完整性，命令行 verify 用于重建出的证据或台账目录。验证摘要相符只能说明文件一致。确认截图、录入数字、判断和原件的关系仍需人工复核。未公开材料禁止直接发布。
