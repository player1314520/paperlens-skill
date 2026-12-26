# 运行和计划文件

## 环境

在技能目录（含 SKILL.md）中使用 Python 3.10+。建议在新的虚拟环境内安装。如果已有兼容的 OpenCV，不要在同一环境重复安装多个 cv2 发行包。

```sh
python -m pip install -r requirements.txt
cd scripts
python paperlens.py --help
python paperlens.py demo trial
python paperlens.py verify trial/evidence --inputs trial/inputs
```

Windows 可将 `python` 换成 `py -3`，或使用虚拟环境内解释器的完整路径。命令以下均以 scripts 为当前目录，输入、计划与输出路径可为绝对路径。演练当然也可以放在任意全新可写目录。数字与回归需要 NumPy，工作簿需要 openpyxl 和 defusedxml，PDF 需要 PyMuPDF，图像需要 Pillow 和 OpenCV。lookup、verify、bundle 只用标准库。正常退出码为 0，错误为非零。**成功生成报告允许存在未覆盖项**，务必检查程序输出、原件清单和 ledger.json。

## 常用操作

```sh
python paperlens.py lookup 10.1371/journal.pone.0344573 lookup.json
python paperlens.py audit inputs run1
python paperlens.py audit inputs run2 --plan plan.json
python paperlens.py audit inputs reviewed --plan plan.json --review review.json
python paperlens.py verify reviewed --inputs inputs
python paperlens.py bundle reviewed internal.zip
python paperlens.py recheck-demo lesson
python paperlens.py collate lesson/records.csv history --changes lesson/changes.csv
python paperlens.py verify history
```

- recheck-demo 生成原页复读、误差区间和台账的合成练习。collate 只读取两份表，按论文、版本和问题号回放人工更正。台账 verify 不传 --inputs。详见 [计划字段、网页导入与更正记录](recheck.md)。
- lookup 将一条公开 DOI 发送到 Crossref、DataCite 与 OpenAlex，只保存返回的匹配字段和失败状态。不下载正文，勿把机密题名、未公开 DOI 或整篇正文发出。只开本地审查时跳过此命令。
- audit 递归处理唯一指定的材料目录。只放与本案相关的原件，别指向主目录。不会执行作者代码、自动加载原件里的计划或把文件上传。全新输出路径应在原件目录之外。中途失败留下的文件不算已完成的证据包。
- 先阅读演练生成的 `trial/plan.json`。审查真实论文时只保留能据原件核实的项目，重新确定各个字段，尤其是位置、单位、序列、容差和模型。不要沿用示例数值去搜别的论文。

## 如何写 plan.json

按页复读的 pages、末位精度复算的 rounding 可以单独运行，也能和以下各模块并用。完整示例见 [原页复查与更正](recheck.md)。

UTF-8 JSON 对象。各模块可选。文件名一律相对于输入根目录，以 / 分隔。sources 记录外部来源，建议写明取得日期、固定标识与原件位置。与命令参数不同，计划内不接受绝对路径、上级目录、链接或路径别名。

```json
{
  "title": "同一测试集的评测能否复现",
  "context": "只比较第二版主表及其附件",
  "sources": [{"file":"current.pdf","origin":"出版方页面，表 3，访问日期记录在项目台账","version":"v2"}],
  "versions": [{"a":"previous.pdf","b":"current.pdf"}],
  "splits": [{"file":"split.csv","key":"entity","group":"split"}],
  "replays": [{"file":"predictions.csv","metric":"rmse","contrast":["original","matched"]}],
  "ridge": [{"file":"regression.csv","entity":"entity","split":"split","target":"y","features":["f1","f2"],"penalty":0.5}]
}
```

- **versions** 给两份 UTF-8 文本或有文字层的 PDF。逐行输出 unified diff。页码变化会影响对齐，回到原件核版。图像变化需另查。
- **splits** 给逻辑样本键和集合列，按去首尾空白后的原字符串比较。CSV 第一行为表头。不同交叉验证折分开执行，实体、场景、视场、患者、序列要选择真正对应独立采样单位的键。输出重叠行位置，未写出键值。
- **replays** 要求 CSV 含 `condition,seed,id,y,baseline,candidate`，每行一个样本与两种方法预测。各条件的 (seed,id) 集合和对应真值须完全相同。分类只接收数值型硬标签，用 error_rate。回归用 rmse 或 mae。contrast 可省，指定时为两个条件名，按前减后。逐种子先算误差，再把种子等权平均。每组优势为基线误差减候选误差。有至少 8 个种子时附 2,000 次按种子有放回重采样的百分位区间。种子不独立时仅描述波动。
- **ridge** 只适合表格数值回归。每行一条记录，split 取 train 或 test。先固定惩罚系数和特征，剔除与测试实体重叠的训练行，训练集内标准化。训练两条主线、16 次等样本量随机缩减及 16 次置乱训练标签。结果是泄漏敏感性诊断。标签置乱不能排除所有泄漏。 两组分别使用 NumPy default_rng 的 600–615 和 900–915 号种子，结果数组与种子数组按位置一一对应。
- 以上带列名的计算模块读取 UTF-8 逗号分隔 CSV，表头不得重复。重放及划分最多 20 万行。独立重训最多 5 万行、128 个数值特征。为避免把评测结果当作待审源表，计划里的分组、预测、回归及曲线参照 CSV 不再次参加无差别数列筛查。

## 矢量图反演

适用于**已知真值与候选扰动序列**的线性坐标图。只支持同一页、轴对齐的实心矢量点。没有候选序列时先做图面读数和残差分析，不要虚构 z。可用 PyMuPDF 的 `page.get_drawings()` 查看绘图对象的 rect、fill、宽高，回到原页用图例确认。将下列对象放入计划的 `vectors` 数组。

```json
{
  "pdf":"figure.pdf","page":1,"label":"A","reference":"reference.csv",
  "x_ticks":[[70,-1],[370,1],[220,0]],
  "y_ticks":[[190,1.5],[370,-1.5],[280,0]],
  "x_tolerance":0.00002,"y_tolerance":0.00002,
  "roi":[70,190,370,370],"fill_rgb":[0.87,0.28,0.14],"diameter_pt":[4.5,6.2],
  "model":"additive","declared_scale":0.12
}
```

每个刻度是 [PDF 坐标, 数据坐标]。前两个定标，第三个及以后验证。原点为未旋转页左上角，y 向下，PDF 单位为 pt。roi 为左上右下。fill_rgb 为 0 至 1 浮点，每通道允许 0.025 偏差。diameter_pt 为外接框两边都必须满足的尺寸范围。容差用数据单位表示，先根据刻度、量化、线宽确定，再看结果。不要为了命中放宽容差。

参照 CSV 表头为 `x,truth,z`，至少 12 行。按 x 单调配对，禁止重叠窗口或少点。先按 x 排序，前 2/3 最小二乘拟合无截距系数，后 1/3 检查最大残差。加性模型为 y=truth+s·z，乘性模型为 y=truth+s·truth·z。保留每个点在原页的绘图对象索引、坐标、重算值和阶段。另一模型不可辨识时明确注明。只对当前参照、位置和误差假设成立，不能据此证明训练使用哪个噪声。

## 容量与未覆盖项

输入按普通文件逐份计算 SHA-256，超过 128 MiB 的文件、链接、环境目录和部分密钥扩展不处理。筛查上限不是保密机制，不能把隐私数据混入案例。
- PDF 最多 160 页，纯文本源文件最多 4 MB，Python 静态检查至多 1 MB。没有 OCR。PDF 嵌入图以对象为单位，默认不自动切分整组子图，重复引用同一对象只记一次特征。
- 表格按表前 5,000 行和 96 列，跨文件最多 96 个合格连续数值段、每段前 512 个值，段长至少 12。只扫描列，不做任意排列。忽略纯等距列的两列仿射比对。随机流只比较 tables.json 列出的种子、NumPy 两类发生器、正态或均匀及偏移 0–2。无命中不能排除其他算法。
- 图像最多 20 张有效纹理图，单张最多 2,400 万像素、短边至少 80 像素，长边缩到不超过 1,200。几何点、矩阵和框对应缩放后的灰度工作图。自动匹配覆盖图间比较，不涵盖所有同图内克隆。更多面板按原图号切开，保留对应表并安排交叉批次。
- 结构化日志含相对路径、源文片段、公式、原图对照及衍生预测。即使没打包原件也应留在获准范围内。
