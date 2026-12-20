# CUHKSZTA1220 · AI 作业批改

CUHKSZTA 的精简本地运行版本。选择学生作业和评分要求，完成 OCR、AI 评分、人工审核，再导出成绩、评语。

本版本附带一份 [AIE6001 第一次作业样例](Data/AIE6001a1/)，包含原题、参考答案、评分细则和一份匿名学生解答。仓库不包含 API 密钥、成绩等。

## 启动

下载 `CUHKSZTA1220` 分支并解压，或使用 Git 克隆该分支。在包含 `run_cuhkszta.py` 的项目根目录打开终端。需要 Python 3.10 或更新版本。

**Windows（Git Bash 或 PowerShell）**

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -X utf8 run_cuhkszta.py
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_cuhkszta.py
```

首次运行需创建虚拟环境并安装依赖。之后在项目目录执行对应平台的最后一条命令即可。浏览器打开 [本地批改页面](http://127.0.0.1:8501)。

macOS / Linux 也可运行 `bash start_local.command`。

**无需运行 `.env.example`。** 它是可选的配置模板。启动界面和审阅已有成绩均无需 `.env` 或 API 密钥。批改新作业时，可直接在页面填写 OCR 和评分服务的配置。若希望保存在本机，可将 `.env.example` 复制为项目根目录下的 `.env`，编辑后重启程序。密钥只填在本地 `.env` 或页面中。

## AIE6001 第一次作业样例 

为保护敏感信息，我们不提供我们在AIE1101、AIE1901、AIE6001等课程的完整测试作业数据，仅提供一个AIE6001的匿名测试样例。批改时，选择“批改新作业”，填写课程号 `AIE6001`、作业号 `1`，作业名称可填 `assignment 1`。以下路径均相对于项目根目录，配置模板已填入样例路径。

| 用途 | 路径 |
| --- | --- |
| 作业题目（供查阅） | [Data/AIE6001a1/questions/Assignment_1_AIE6001_Fall2026.pdf](Data/AIE6001a1/questions/Assignment_1_AIE6001_Fall2026.pdf) |
| 参考答案文件 | [Data/AIE6001a1/answers/answer.md](Data/AIE6001a1/answers/answer.md) |
| 评分细则文件 | [Data/AIE6001a1/rubric/rubric.json](Data/AIE6001a1/rubric/rubric.json) |
| 学生提交文件夹 | [Data/AIE6001a1/submissions/](Data/AIE6001a1/submissions/) |

样例的姓名和学号均为占位值。批改时仅选择 `submissions` 作为学生提交文件夹。评分细则包含 10 个评分项，原始满分为 110 分，最高记录 100 分。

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

## 自行准备文件和 API

学生提交命名为 `姓名_学号_描述.pdf`；支持 PDF、JPG、JPEG、PNG，同一学生多个附件合并评分。参考答案使用 `.md` / `.txt`，以 `## 1.` 等题号标题组织；评分细则为包含 `items`、`question_no`、`max_score` 的 JSON。

新作业可按 `Data/<课程号>a<作业号>/` 建立独立目录，沿用样例中的四个子目录。请将真实作业放在新目录中，避免覆盖已纳入版本管理的样例文件。批改结果默认写入 `Results/`。

### API 配置

识别方式可选 MinerU 或多模态模型。评分服务需填写模型名称、接口地址和密钥。多模态 OCR 可以单独配置，也可以复用支持图片输入的评分服务。按所选服务申请密钥即可。

MinerU (OCR) API申请: https://mineru.net/OpenSourceTools/Extractor

千问API申请: https://platform.qianwenai.com/home/

DeepSeek API申请: https://platform.deepseek.com/usage

## 命令行与测试

```bash
.venv/bin/python run_local_grading.py --course AIE6001 --assignment 1 \
  --submissions ./Data/AIE6001a1/submissions \
  --answer ./Data/AIE6001a1/answers/answer.md --rubric ./Data/AIE6001a1/rubric/rubric.json
.venv/bin/python run_local_grading.py --ocr-only
.venv/bin/python run_local_grading.py --regrade
.venv/bin/python run_local_grading.py --student STUDENT_ID

.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
```

命令行批改前需通过 `.env` 或环境变量配置所选服务，示例中的简写命令也需预先配置作业路径。Windows 下将 `.venv/bin/python` 换为 `./.venv/Scripts/python.exe -X utf8`，在 PowerShell 中将多行命令合为一行并去掉续行符 `\`。

`--regrade` 复用 OCR 缓存重新评分，已审核记录默认跳过。测试使用合成材料和模拟服务。

采用 Apache 2.0 许可，见 [LICENSE](LICENSE)。
