# PaperLens ｜ 论文打假与实验复现 Skill

**32 次全胜的模型，换成同一份训练数据还能赢几次？** 在 [浏览器里重跑这组合成实验](https://paperlens.milkyheron41.chatgpt.site/#lab)，点「统一输入」，也可以拖动滑块，下载每次预测。

[打开复核台](https://paperlens.milkyheron41.chatgpt.site/) · [下载 Skill](https://github.com/player1314520/paperlens-skill/releases/latest/download/yuxuan-paperlens.zip) · [原页与更正练习](https://github.com/player1314520/paperlens-skill/releases/latest/download/PaperLens-Recheck.zip) · [配对实验包](https://github.com/player1314520/paperlens-skill/releases/latest/download/PaperLens-Lab.zip) · [方法来源](skills/yuxuan-paperlens/references/methods.md) · [English](#english)

![合成演练中，候选方法在低噪声条件下赢下 32 组配对，统一噪声后 0 组胜出。](docs/investigation.png)

PaperLens 帮助 AI 追查原始材料、提出可推翻的怀疑、运行对照实验，并留下别人可以重新验证的证据。面向需要查论文、审稿、复现实验或投稿前自查的人。

## 1.1 新增了什么

整理 112 篇论文的复核记录时，有一条质疑被撤回了。原先以为公式少了转置符号，放大 PDF 后发现 **T 就在原页上**。后来我们把最容易误读、最需要保留更正的步骤做成了可以复跑的工具。

| 想核实什么 | 打开后可以直接试 |
| --- | --- |
| 提取出的公式少了个字 | [对照原页和文字](https://paperlens.milkyheron41.chatgpt.site/#read)。框选局部，保留物理页码、坐标和原件 SHA-256，换阅读器再查。 |
| 表里的误差为什么对不上 | [把 0.0860 改成 0.0800](https://paperlens.milkyheron41.chatgpt.site/#calculate)。观察原表末位精度如何影响 SSE、MSE、RMSE 或 MAE 的判定。 |
| 同一问题有多处证据、更正过几次 | [看这批记录的匿名复盘](https://paperlens.milkyheron41.chatgpt.site/#field)。按论文、版本、问题归组，撤回和重开都留下依据。 |

主表 598 条取证记录归为 375 组，5 次更正中 1 组撤回、4 组修订。余下 374 组里，241 组能在原文定位，104 组依赖特定条件，29 组还缺材料。**以上为工作量统计，不能据此认定论文错误或研究不端。** 原页演示、误差复算和下方的模型实验均使用合成材料。

网页在浏览器中处理所选 PDF。导出的 ZIP 含选区和修改记录，原件请另行保管。解压后可重跑 `plan.json`，在命令行中校验派生文件。详细说明见[原页复查、复算与更正记录](skills/yuxuan-paperlens/references/recheck.md)。

## 跟着一条疑点查到底

我们制作了一份带已知问题的**合成论文和附件**。两幅图都写着噪声系数为 0.12，B 组的点却明显贴近真值。单看图形不足以下结论，下面是随附演练实际执行的检查。

1. **从 PDF 找回 48 个点。** 每个面板用两个刻度定标，第三个刻度验证。逐点记录坐标和图形对象序号，与另存的真值和候选扰动向量对齐。
2. **外推到没参与拟合的点。** 每组用前 16 点估计噪声系数，再看后 8 点。A 约为 0.12，B 约为 0.03。两组留出最大偏差都小于 0.000001。试换乘性误差模型，结果仍不能解释 B 的标注。
3. **把图面差异拿去做受控试验。** 独立训练两种岭回归模型，用 32 个配对种子改变观测条件。每次试验都保留真值、两组预测和误差。
4. **检查是否真的改变排名。** 先看同一模型、同一输入的零差对照，再比较统一和交换噪声两种条件。以基线 RMSE 减候选 RMSE 计算优势，正值表示候选更好。

| 条件 | A / B 噪声系数 | B 胜出的组数 | 平均优势 |
| --- | --- | ---: | ---: |
| 按图面拟合的条件 | 0.12 / 0.03 | 32 / 32 | +0.02948 |
| 统一条件 | 0.12 / 0.12 | 0 / 32 | −0.01166 |
| 交换两组条件 | 0.03 / 0.12 | 0 / 32 | −0.04406 |
| 同模型同输入对照 | 0.12 / 0.12 | 0 / 32，全部打平 | 0 |

这个演练证明了**输入差异足以改变此处的排序**。遇到真实论文，还必须查导图数据、实际送入模型的输入及运行日志，才能区分展示错误和实验条件变化。这里没有指向任何现实作者或论文。

## 还可以追查什么

| 线索 | 实际执行 | 留下的证据 |
| --- | --- | --- |
| 局部图片换了方向或被裁切 | 在原向和镜像方向配准，剔除不符合几何变换的对应点 | 并排图、红青叠加、关键点、原图框与变换矩阵 |
| 一组测量值像生成数据 | 对有限的 NumPy 随机序列和跨列仿射关系分段拟合，按同一来源归组 | 工作表与单元格、搜索范围、拟合误差、留出偏差 |
| 工作簿行序与公式不一致 | 读取公式、缓存缺失、隐藏表、样式切换、计算链 | 原始位置及后续核验线索，不将计算链直接当编辑历史 |
| 训练和测试可能重叠 | 查实体键交集，固定测试集，做剔除重叠、等量随机删样和置乱标签对照 | 重叠记录位置、34 次独立岭回归拟合的结果 |
| 最好成绩来自哪次试验 | 比较文稿版本、查看静态源码、重放逐样本预测 | 差异块、可疑调用所在行、逐种子配对及对照差 |
| 引文、数据和更正记录 | 显式查询公开 DOI，核对 Crossref、DataCite、OpenAlex | 记录候选与查询失败，按原出版通知确定结论 |

![合成纹理的局部镜像与缩放。前两栏是各自原图，第三栏为配准后叠加。](docs/registration.png)

上图是程序从合成纹理中找回的局部区域。两边相似处在叠加后接近灰色，周边纹理并不一致。图例、共用对照、同一样本视野和合法复用都需要回到图注核查。

## 安装并跑一次

下载 [yuxuan-paperlens.zip](https://github.com/player1314520/paperlens-skill/releases/latest/download/yuxuan-paperlens.zip)，把解压出的完整目录放入 Codex 项目的 `.agents/skills/` 或 Claude Code 项目的 `.claude/skills/`。若从源码安装，复制 [skills/yuxuan-paperlens](skills/yuxuan-paperlens)。在新的会话直接指定技能。

```text
请用 $yuxuan-paperlens 深挖这篇论文的核心对比实验。
沿图注追到原图、数据和代码，优先检验最可能的正常解释。
做能区分两种解释的对照，保留原始位置、每轮结果、未查项和可复查证据包。
```

不使用 AI 也可以跑离线演练。在安装好的技能目录或源码的 `skills/yuxuan-paperlens` 中执行。推荐 Python 3.11–3.13 独立环境，Windows 可用 `py -3` 替换 `python`。

```bash
python -m pip install -r requirements.txt
python scripts/paperlens.py recheck-demo lesson
python scripts/paperlens.py verify lesson/reviewed --inputs lesson/inputs
python scripts/paperlens.py verify lesson/history
python scripts/paperlens.py demo trial
python scripts/paperlens.py verify trial/evidence --inputs trial/inputs
```

原页练习从 `lesson/inputs/sample.pdf` 开始。先读原件，再到 `lesson/reviewed/index.html` 看判断依据，`lesson/history/index.html` 可回看撤回经过。

配对实验打开 `trial/evidence/index.html`，再看 `vectors/` 里的逐点还原和 `replay/` 里的逐种子结果。想先看成果，可以直接解压 [PaperLens-Lab.zip](https://github.com/player1314520/paperlens-skill/releases/latest/download/PaperLens-Lab.zip)，打开其中的 `evidence/index.html`。

## 换成自己的材料

```bash
python scripts/paperlens.py audit inputs first-pass
python scripts/paperlens.py audit inputs experiment --plan plan.json
python scripts/paperlens.py verify experiment --inputs inputs
python scripts/paperlens.py bundle experiment internal.zip
```

先把获准读取的 PDF、代码、表格和原图放入独立的 inputs 文件夹。第一步会自动筛查，**矢量反演、数据划分、训练与配对重放需要按论文定义填写计划**。从演练的 `plan.json` 或[计划字段说明](skills/yuxuan-paperlens/references/commands.md)开始。输出目录须为新路径。只在显式运行 lookup 时发送一条公开 DOI。宿主 AI 的联网检索与文件处理由所用环境控制。

| 想解决的问题 | 入口 |
| --- | --- |
| 去哪里找附件、版本和发布记录 | [追原件](skills/yuxuan-paperlens/references/pursuit.md) |
| 取图、反推条件和排除伪线索 | [取证手册](skills/yuxuan-paperlens/references/forensics.md) |
| 独立重训与复现实验怎么设计 | [实验手册](skills/yuxuan-paperlens/references/replication.md) |
| 怎么复查、排除或保留一条命中 | [证据包交接](skills/yuxuan-paperlens/references/evidence.md) |
| 如何检查自己安装的版本 | 从源码根目录运行 `python -B -m unittest discover -s tests -v` |

## 使用边界

工具不会自动执行论文作者的代码，也不会自动举报。缺少原始日志时，须把图面核验、已有输出重算和独立重训分开。有限候选集没有命中不能排除其他生成方式，单一命中、复现失败或缺少材料也不等于存在学术不端。内部包可能包含敏感片段、公式和图像，分享前要逐项复核范围和授权。

## English

**PaperLens is an evidence-first research integrity skill.** It connects chart reconstruction, partial-image registration, spreadsheet tracing, leakage checks and paired model experiments to a verifiable local evidence package. The included investigation is synthetic. It is designed to test rival explanations, not to assign intent.

Extract the [skill ZIP](https://github.com/player1314520/paperlens-skill/releases/latest/download/yuxuan-paperlens.zip) under your project's `.agents/skills/`. Install the dependencies from the skill folder and run `python scripts/paperlens.py demo trial`. Open `trial/evidence/index.html` or download the [prepared lab](https://github.com/player1314520/paperlens-skill/releases/latest/download/PaperLens-Lab.zip). Instructions and report labels are in Chinese. Ask the agent to present its review in your preferred language.
