"""Local-only command; no Canvas credentials or connection required."""
import argparse
import json
from canvas_ta.local_pipeline import run_local_pipeline

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地 PDF → MinerU OCR → DeepSeek 评分")
    parser.add_argument("--ocr-only", action="store_true", help="只进行 MinerU OCR，不调用评分模型")
    parser.add_argument("--regrade", action="store_true", help="重新评分，保留 OCR 缓存和旧评分历史")
    args = parser.parse_args()
    paths = run_local_pipeline(ocr_only=args.ocr_only, reuse_valid_results=not args.regrade)
for path in paths:
    print(path)
if not args.ocr_only:
    failed = [path for path in paths if json.loads(path.read_text(encoding="utf-8")).get("error")]
    if failed:
        print(f"{len(failed)} 份评分失败，详见结果文件；OCR 和可用响应已保留。")
        raise SystemExit(1)
