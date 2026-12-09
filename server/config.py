from dotenv import load_dotenv
from pathlib import Path
import os

# Load environment variables
load_dotenv()

# ── API Keys ──────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

if not ANTHROPIC_API_KEY:
    raise ValueError("ERROR: Missing required environment variable: ANTHROPIC_API_KEY")

# ── Server Identity ───────────────────────────
SERVER_NAME: str = os.getenv("SERVER_NAME", "my-mcp-server")
VERSION_NUMBER: str = os.getenv("VERSION_NUMBER", "1.0.0")
INSTRUCTIONS: str = os.getenv("INSTRUCTIONS", "MCP Server for AI Agent")

# ── File & Result Limits ──────────────────────
MAX_FILE_SIZE: int = 1 * 1024 * 1024    # 1 MB in bytes
MAX_RESULTS: int = 50
MAX_PATH_LENGTH: int = 260
MAX_DIRECTORY_ENTRIES = 100

BASE_DIR = Path(__file__).resolve().parent.parent

# ── Excluded Extensions & Hidden files ────────────
EXCLUDED_EXTENSIONS: list = [".pyc", ".log", ".tmp"]
EXCLUDED_DIRECTORIES: list = ["__pycache__", ".git", "mcp-env", ".pytest_cache"]
EXCLUDE_HIDDEN_FILES = True

WRITE_ALLOWED_DIRECTORIES = [BASE_DIR / "docs", BASE_DIR / "data"]
ALLOWED_WRITE_EXTENSIONS = {".txt", ".md", ".json", ".csv"}
MAX_PATH_LENGTH = 255
EXCLUDED_DIRECTORIES = ["__pycache__", ".git", "mcp-env", ".pytest_cache"]

# ──  Search & Result Limits ────────────────────
MAX_SEARCH_RESULT = 50

# ── Timeout Settings ──────────────────────────
TOOL_TIMEOUT: int = 20      # seconds
SESSION_TIMEOUT: int = 300  # seconds

# ── Validation ────────────────────────────────
if TOOL_TIMEOUT <= 0:
    raise ValueError("TOOL_TIMEOUT must be positive")

if SESSION_TIMEOUT <= 0:
    raise ValueError("SESSION_TIMEOUT must be positive")

if MAX_FILE_SIZE <= 0:
    raise ValueError("MAX_FILE_SIZE must be positive")

# ── Path Configuration ────────────────────────
PROJECT_ROOT = BASE_DIR

ALLOWED_DIRECTORIES: list[Path] = [
    PROJECT_ROOT / "docs",
    PROJECT_ROOT / "data",
    PROJECT_ROOT / "resources",
    PROJECT_ROOT / "tests"
]

# Auto-create allowed directories if missing
for directory in ALLOWED_DIRECTORIES:
    directory.mkdir(parents=True, exist_ok=True)

# ── Log File Path ─────────────────────────────
LOGS_DIR = PROJECT_ROOT / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE: str = str(LOGS_DIR / "mcp_server.log")

# ── Config Summary ────────────────────────────
def get_config_summary() -> dict:
    return {
        "server_name": SERVER_NAME,
        "version": VERSION_NUMBER,
        "tool_timeout": TOOL_TIMEOUT,
        "session_timeout": SESSION_TIMEOUT,
        "max_file_size": MAX_FILE_SIZE,
        "max_results": MAX_RESULTS,
        "allowed_directories": [str(d) for d in ALLOWED_DIRECTORIES],
        "log_file": LOG_FILE,
    }

