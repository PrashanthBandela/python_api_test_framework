import shutil
from pathlib import Path


def merge_allure_results(results_root: Path, destination: Path) -> int:
    destination.mkdir()
    result_count = 0
    result_dirs = [results_root / "allure-results", *results_root.glob("*/allure-results")]
    for results in result_dirs:
        if not results.is_dir():
            continue
        for source in results.iterdir():
            if not source.is_file():
                raise ValueError(f"Unexpected Allure result entry: {source}")
            target = destination / source.name
            if target.exists():
                raise ValueError(f"Duplicate Allure result file: {source.name}")
            shutil.copy2(source, target)
            result_count += source.name.endswith("-result.json")
    if not result_count:
        raise ValueError("No Allure test results were produced.")
    return result_count
