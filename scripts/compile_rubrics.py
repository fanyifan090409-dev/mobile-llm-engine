#!/usr/bin/env python3
"""rubric v2 编译门：校验全部 rubric，表达式预编译，依赖无环。

用法：
  python3 scripts/compile_rubrics.py
  python3 scripts/compile_rubrics.py --rubrics train/eval/private/rubrics_v2.json
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rubric_v2 import load_rubrics

DEFAULT_RUBRICS = Path(__file__).resolve().parents[1] / "train/eval/private/rubrics_v2.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rubrics", default=str(DEFAULT_RUBRICS))
    args = parser.parse_args()

    data, errors = load_rubrics(args.rubrics)
    tasks = [t for t in (data.get("tasks") or []) if isinstance(t, dict)]
    units = sum(len(t.get("units") or []) for t in tasks)
    print(f"rubrics: {args.rubrics}")
    print(f"tasks: {len(tasks)}  units: {units}")
    for task in tasks:
        table = ", ".join(f'{u.get("id")}:{u.get("kind")}'
                          for u in task.get("units") or [] if isinstance(u, dict))
        print(f"  {task.get('taskId')}  {table}")
    if errors:
        print(f"\nFAIL {len(errors)} error(s):")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("\nOK 编译通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
