"""Settings for agent runs. Change them here, never inside the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"
RUNS_DIR = ROOT / "runs"

MODEL = "claude-haiku-5-5"   # check the exact name in the Anthropic Console
MAX_TOKENS = 12000           # per model reply; a full report needs several thousand

MAX_TOOL_CALLS = 10          # data tools per run (submit_report not counted)
MAX_TURNS = 15               # model replies per run, whatever happens
MAX_REPORT_ATTEMPTS = 2      # first try + one correction
MAX_CUT_OFF_REPLIES = 2      # replies cut off by MAX_TOKENS before the run stops