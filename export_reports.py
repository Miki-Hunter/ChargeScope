"""将一份离线日志导出为完整的中文报表。"""
import argparse
from pathlib import Path

from ChargeScope import logs
from ChargeScope.engine import Trace


def export(source, dest, include_other=False):
    trace = Trace(logs.read(source), include_other=include_other)
    dest.mkdir(parents=True, exist_ok=True)
    outputs = [(dest / f"{source.stem}_{label}.{ext}", mode) for label, ext, mode in (
        ("报文简表", "csv", True),
        ("信号明细", "csv", "signals"),
        ("回放报告", "xlsx", "xlsx"),
    )]
    for path, _ in outputs:
        if path.exists():
            raise FileExistsError(f"已存在 {path}，请更换输出目录")
    print(f"{trace.count} 个物理帧，{len(trace.rows)-trace.count} 个逻辑整包")
    for path, mode in outputs:
        print(path, logs.write(path, trace, report=mode), "条记录")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--include-other", action="store_true", help="包含 MIX V2 数据库未定义的其他帧")
    args = parser.parse_args()
    export(args.source, args.dest, args.include_other)
