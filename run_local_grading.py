"""Local-only grading command."""
import argparse
import json
from canvas_ta.local_pipeline import run_local_pipeline

def main() -> int:
    parser = argparse.ArgumentParser(description="本地作业 OCR 与 AI 评分")
    parser.add_argument("--ocr-only", action="store_true", help="只识别，不调用评分模型")
    parser.add_argument("--regrade", action="store_true", help="复用 OCR 缓存，重新评分")
    parser.add_argument("--course", help="课程号")
    parser.add_argument("--assignment", help="作业号")
    parser.add_argument("--submissions", help="学生提交文件夹")
    parser.add_argument("--answer", help="参考答案文件")
    parser.add_argument("--rubric", help="评分细则 JSON")
    parser.add_argument("--results", help="结果根目录")
    parser.add_argument("--ocr-provider", choices=["mineru", "vision"])
    parser.add_argument("--student", help="只批改指定姓名或学号的一名学生（包含其全部附件）")
    args = parser.parse_args()
    from canvas_ta.local_setup import build_settings, load_project
    updates = load_project()
    for arg, key in (("course", "course_id"), ("assignment", "assignment_id"),
                     ("submissions", "submissions_dir"), ("answer", "answer_path"),
                     ("rubric", "rubric_file"), ("results", "results_dir"), ("ocr_provider", "ocr_provider")):
        if getattr(args, arg) is not None:
            updates[key] = getattr(args, arg)
    paths = run_local_pipeline(settings=build_settings(updates), ocr_only=args.ocr_only,
                               student_selector=args.student,
                               reuse_valid_results=not args.regrade)
    for path in paths:
        print(path)
    if not args.ocr_only:
        failed = [p for p in paths if json.loads(p.read_text(encoding="utf-8")).get("error")]
        if failed:
            print(f"{len(failed)} 份评分失败，请检查结果文件。")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
