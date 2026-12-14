"""Kernel-enforced Landlock sandbox wrapper executing Tesseract OCR safely."""

import os
import sys
import warnings

warnings.filterwarnings("ignore", message="agt-sandbox is deprecated", category=DeprecationWarning)
from agent_sandbox import NonoSandboxProvider, SandboxConfig  # noqa: E402

INPUT_MOUNT = "/input"
SCRATCH_MOUNT = "/scratch"


def launch_confined_ocr() -> None:
    artifact_path = os.environ.get("ARTIFACT_INPUT_PATH")
    if not artifact_path:
        print("ARTIFACT_INPUT_PATH environment variable missing", file=sys.stderr)
        sys.exit(1)

    landlock = NonoSandboxProvider()
    if not landlock.is_available():
        print("Kernel Landlock unavailable (requires Linux >= 5.13); refusing unsandboxed OCR.", file=sys.stderr)
        sys.exit(1)

    sandbox_cfg = SandboxConfig(
        timeout_seconds=25,
        memory_mb=200,
        cpu_limit=0.5,
        network_enabled=False,
        read_only_fs=True,
        input_dir=INPUT_MOUNT,
        output_dir=SCRATCH_MOUNT,
        env_vars={"ARTIFACT_INPUT_PATH": artifact_path},
    )

    sandbox_agent = "isolated-ocr-worker"
    session = landlock.create_session(sandbox_agent, config=sandbox_cfg)
    try:
        with open("/worker/tesseract_task.py", "r", encoding="utf-8") as handle:
            task_code = handle.read()
        outcome = landlock.execute_code(sandbox_agent, session.session_id, task_code).result
    finally:
        landlock.destroy_session(sandbox_agent, session.session_id)

    if outcome.stdout:
        print(outcome.stdout, end="")
    if outcome.stderr:
        print(outcome.stderr, file=sys.stderr, end="")
    sys.exit(outcome.exit_code)


if __name__ == "__main__":
    launch_confined_ocr()
