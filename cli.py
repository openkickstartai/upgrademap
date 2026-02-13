"""UpgradeMap CLI entry point."""
import argparse
import json
import sys
from upgrademap import (
    extract_api, diff_api, scan_directory, analyze_impact, format_report
)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="upgrademap",
        description="Analyze upgrade impact before changing a single line of code",
    )
    parser.add_argument("--old-api", required=True, help="Old API source file")
    parser.add_argument("--new-api", required=True, help="New API source file")
    parser.add_argument("--project", required=True, help="Project directory to scan")
    parser.add_argument("--package", required=True, help="Package name to analyze")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="Output machine-readable JSON")
    args = parser.parse_args(argv)
    with open(args.old_api, encoding="utf-8") as f:
        old_api = extract_api(f.read())
    with open(args.new_api, encoding="utf-8") as f:
        new_api = extract_api(f.read())
    changes = diff_api(old_api, new_api)
    if not changes:
        print("No breaking changes detected between API versions.")
        return 0
    usages = scan_directory(args.project, args.package)
    report = analyze_impact(changes, usages)
    if args.as_json:
        data = {
            "total_usages": report.total_usages,
            "affected_usages": report.affected_count,
            "affected_files": report.affected_files,
            "impacts": [{"file": i.usage.filepath, "line": i.usage.line,
                         "symbol": i.usage.symbol, "change_type": i.change.change_type,
                         "detail": i.change.detail} for i in report.impacts],
        }
        print(json.dumps(data, indent=2))
    else:
        print(format_report(report))
    return 1 if report.affected_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
