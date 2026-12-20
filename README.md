# CUHKSZTA1217 · AI 作业批改

CUHKSZTA 的精简本地运行版本。选择学生作业和评分要求，完成 OCR、AI 评分、人工审核，再导出成绩、评语。

本版本仅包含运行代码、测试、CUHKSZ 标识和文档，不附带学生作业、参考答案、成绩或账号配置。

## 启动

需要 Python 3.10 或更新版本。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_cuhkszta.py
```

浏览器打开  http://127.0.0.1:8501

macOS / Linux 也可运行 `bash start_local.command`。

## 使用

- 启动页选择“批改新作业”，按五个步骤填写课程、文件路径、模型和评分提示词。最后点击“开始 AI 批改”，自动进入进度页开始处理。
- OCR 可选 MinerU 或多模态模型；OCR 和评分可分别设置 API、Key、模型及输出上限。
- 进度页支持暂停、继续、停止和退出。暂停与停止在当前 API 请求结束后生效，已完成结果保留。
- 批改期间可打开已完成结果进行审核。点击“完成审核并查看下一份”会自动保存并跳转，跳过已审核学生。
- 已有成绩可通过启动页“审阅已批改作业”直接打开，无需配置 API。
- 审阅页面提供更大的作业预览和文字；顶部按钮返回启动页。
- 成绩面板可导出 CSV，或按 Blackboard 下载的成绩册模板填入已审核成绩。
- 使用学生花名册匹配学号和邮箱，配置 SMTP 后可发送已审核评语。
- 页面顶部切换中文 / English；学生评语默认英文，可在评分提示词步骤单独调整。

## 自行准备文件或者API

为保护敏感信息，我们不提供我们在AIE1101、AIE1901、AIE6001等课程的完整测试作业数据，仅提供一个AIE6001的匿名测试样例。

学生提交命名为 `姓名_学号_描述.pdf`；支持 PDF、JPG、JPEG、PNG，同一学生多个附件合并评分。参考答案使用 `.md` / `.txt`，以 `## 1.` 等题号标题组织；评分细则为包含 `items`、`question_no`、`max_score` 的 JSON。

建议在本地按 `Data/<课程号>/<作业号>/` 存放材料，并在启动页选择路径。结果默认写入 `Results/`。

配置可直接在页面填写，也可复制 `.env.example` 为 `.env` 后填写。

### 以下API需要在平台页面中自行填入：

MinerU (OCR) API申请: https://mineru.net/OpenSourceTools/Extractor

千问API申请: https://platform.qianwenai.com/home/

DeepSeek API申请: https://platform.deepseek.com/usage

## 命令行与测试

```bash
.venv/bin/python run_local_grading.py --course COURSE101 --assignment A1 \
  --submissions ./Data/submissions --answer ./Data/reference.md --rubric ./Data/rubric.json
.venv/bin/python run_local_grading.py --ocr-only
.venv/bin/python run_local_grading.py --regrade
.venv/bin/python run_local_grading.py --student STUDENT_ID

.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
```

`--regrade` 复用 OCR 缓存重新评分；已审核记录默认跳过。测试使用合成材料和模拟服务。

采用 Apache 2.0 许可，见 [LICENSE](LICENSE)。
