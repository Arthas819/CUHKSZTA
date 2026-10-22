# CanvasTA 使用说明

课程作业的 AI 辅助批改工具。流程是：**MinerU 云端 OCR 识别提交文件 → DeepSeek 按评分细则逐题打分 → 网页界面人工审核**。

AI 只给参考分、逐题依据和疑点，**最终分数由您确定**。全部在本地跑，不连接 Canvas，也不需要 GPU（识别与评分都在云端完成）。

---

## 一、要配置的东西

> 下面所有命令都在**项目根目录**（即本文件所在的文件夹）里执行——配置里的数据路径是相对路径，换到别的目录执行会找不到文件。

**1. 装环境**（需要一个 Python 3.11 以上的解释器，实测环境 3.13.3）

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**2. 申请两个 Key**，都是云端服务，需要联网：

| Key | 用途 | 申请地址 |
|---|---|---|
| `MINERU_API_KEY` | OCR 识别 | https://mineru.net |
| `LLM_API_KEY` | DeepSeek 评分 | https://platform.deepseek.com |

**3. 复制配置模板，填入上面两个 Key**

```bash
cp .env.example .env
chmod 600 .env
```

模板里的路径已经指向随包的 `真实数据/`（AIE6001 Assignment 1，53 名学生、237 页，跑一次约 20–30 分钟），**除了那两个 Key，其余都不需要改**——模型、路径、题数都是配好的。

> 想先小规模确认 Key 能不能用，不必直接跑满 53 人：新建一个目录放进去 1–2 份提交文件，把 `.env` 里的 `SUBMISSIONS_DIR` 指向它，`RUBRIC_FILE`、`ANSWER_FILE` 保持不变即可，几分钟就能出结果。

---

## 二、怎么操作

```bash
.venv/bin/python run_local_grading.py     # 批改（已完成的部分会自动复用，不重复计费）
./start_local.command                     # 打开审核界面 http://127.0.0.1:8501
```

界面里能看到：学生原始提交、AI 逐题得分与扣分依据、每题对应的标准答案、完整 OCR 原文。您可以在页面上**改分数、写评语、标记"审核通过"**，改动保存在该学生的结果文件里。

两个常用选项：

```bash
.venv/bin/python run_local_grading.py --ocr-only   # 只做识别，不调用评分模型（先看页数/成本）
.venv/bin/python run_local_grading.py --regrade    # 复用识别结果，重新评分
```

结果落在 `Results/assignment_1/`，每人一个 JSON（逐题得分、依据、OCR 引用、疑点标记），另有模型原始返回与历史版本。

自检（不联网、不花钱）：

```bash
.venv/bin/python -m pytest tests -q      # 预期 26 passed
```

---

## 三、换成自己的作业

只需要改 `.env` 里的三个路径：

```ini
SUBMISSIONS_DIR=./my_submissions     # 提交文件目录
RUBRIC_FILE=./my_rubric.json         # 评分细则
ANSWER_FILE=./my_answer.md           # 参考答案
```

**提交文件命名约定**：`姓名_学号_任意描述`，例如 `张三_226085001_Assignment 1.pdf`。

- 支持 PDF 和 jpg/png 照片
- 同一学生的多个附件（分页扫描等）会自动合并为一个批改单元
- 同一姓名前缀必须带同一学号，否则流程会拒绝执行

**评分细则**是 JSON，逐项给出题号、满分和判分要点：

```json
{
  "recorded_grade_cap": 100,
  "items": [
    {"question_no": "1", "max_score": 40, "reference_question": "Question 1",
     "criteria": "写出复合函数 10 分；链式法则结构 15 分；结果 15 分"},
    {"question_no": "2.1", "max_score": 8, "criteria": "四个维度各 2 分，独立判分"}
  ]
}
```

`recorded_grade_cap` 是可选项，用于"印刷分合计大于 100、记录分封顶 100"的作业。**参考答案**是纯文本，把标题写成 `## 1.`、`## 2.1` 这样的题号，界面就能把对应段落显示在每题旁边（`真实数据/参考答案.md` 可作范例）。

---

## 四、项目里有什么

```
canvas_ta/                       核心模块
  mineru_client.py               MinerU 云端 API：上传 → 轮询 → 下载，含分批与断点续跑
  local_pipeline.py              本地批改流程：扫描 → 识别 → 评分 → 校验 → 落盘
  grader.py / llm_client.py      评分提示与模型调用
  review_ui.py                   网页审核界面
  config.py                      配置读取
  extractor.py / pipeline.py / canvas_service.py  原版 Canvas 管线（本地批改不使用）
run_local_grading.py             命令行入口
start_local.command              启动审核界面
tests/test_local_mineru.py       26 项集成测试
真实数据/                         AIE6001 A1：53 名学生的提交、花名册、官方评分细则、
                                以及已整理好的 rubric 与参考答案
```

> `上游文档/` 里是本项目所基于的开源项目原有文档，描述它的 Canvas 管线，本地批改不需要读。本项目沿用其 Apache 2.0 许可（见 `LICENSE`）。

---

## 五、使用时要注意

**成本**：识别按页计费、评分按 token 计费。跑之前可以先用 `--ocr-only` 看页数；同一份文件重复运行不会重复识别（结果按文件哈希缓存）。

**结果什么时候不可信**（都是实测中确认过的情况，不是猜测）：

- **识别漏字会直接压低分数**。手写推导没被完整转写时，模型会判"该题未完成"。同一份作业的转写质量不同，分数可能差很多。
- **手写公式和图常被识别成图片、没有对应文字**。这类区域会在评分输入里标注"图片区域未完整转写，需人工查看原件"。
- **手机照片类提交识别率明显偏低**，极端情况下可能识别不出内容，该学生会被标记为"需人工批改原件"而不是判 0 分。
- **每题的步骤分和依据都需要人工复核**。界面给出的疑点标记值得优先看，但标记本身不代表评分正确。
- **同一份作业跑两次，分数会有出入**。实测对比：53 份里 46 份的识别文本两次不同（识别本身有随机性），其中 16 份的分数发生变化，最大差 10 分；还有 1 份识别文本完全相同、分数也变了，说明评分模型同样不是确定性的。所以 AI 给出的是一个**有噪声的参考分**，重跑并不等于"得到那个分数"。需要更稳定的分数，可以跑 2–3 次取平均或中位数。
- 印刷分合计大于 100 的作业按"记录分 = min(原始分, 100)"记录；这类作业如果多数学生接近满分，记录分会在顶部被压缩，区分度主要落在中低分和疑点标记上。

**数据安全**：`真实数据/` 里是真实学生的姓名、学号和卷面内容，**只用于本地复现批改，请勿再转发或公开**。代码和测试里不含任何学生信息。

---

## 六、参考

- MinerU API 文档：https://mineru.net/apiManage/docs
- DeepSeek API 文档：https://api-docs.deepseek.com/api/create-chat-completion/
- 上游开源项目：https://github.com/CyrilHuangZ/CanvasTA （Apache 2.0）
