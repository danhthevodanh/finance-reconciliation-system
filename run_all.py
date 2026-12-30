"""Run the whole month-end payment check on this machine, in order.

    python run_all.py                    # no AI, nothing leaves the machine
    python run_all.py --provider ollama  # exception notes from a local model
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [
    "src/generator/generate_data.py",
    "src/generator/generate_agent_data.py",
    "src/reconcile.py",
    "src/journal.py",
    "src/agent_payments.py",
    "src/debt_monitor.py",
    "src/sql_checks.py",
    "src/excel_report.py",
]


def main() -> None:
    for step in STEPS:
        print(f"\n== {step}")
        subprocess.run([sys.executable, str(ROOT / step)], check=True, cwd=ROOT)
    print("\n== src/ai_assist.py")
    subprocess.run([sys.executable, str(ROOT / "src/ai_assist.py"), *sys.argv[1:]], check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
