"""Base collector protocols, data structures, and safe command execution."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from threading import Event, Thread
from typing import Any, BinaryIO, Protocol


@dataclass
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False
    error_message: str | None = None


def safe_exec(
    args: list[str],
    timeout_seconds: float = 5.0,
    max_bytes: int = 1_000_000,
    *,
    cancel_event: Event | None = None,
) -> CommandResult:
    """Run a fixed command with bounded pipes and a deadline on all platforms."""
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise TypeError("args must be a list of strings")
    if not args or max_bytes < 1 or timeout_seconds <= 0:
        raise ValueError("a command and positive output and time limits are required")

    start_time = time.monotonic()
    if cancel_event is not None and cancel_event.is_set():
        return CommandResult(args, -1, "", "", 0, error_message="Probe cancelled")
    try:
        proc = subprocess.Popen(args, shell=False, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        duration = time.monotonic() - start_time
        return CommandResult(
            args=args,
            returncode=127,
            stdout="",
            stderr=str(exc),
            duration_seconds=duration,
            error_message=f"Executable '{args[0]}' was not found on PATH",
        )
    except PermissionError as exc:
        duration = time.monotonic() - start_time
        return CommandResult(
            args=args,
            returncode=126,
            stdout="",
            stderr=str(exc),
            duration_seconds=duration,
            error_message=f"Permission denied executing '{args[0]}'",
        )
    except OSError as exc:
        return CommandResult(args, 1, "", str(exc), time.monotonic() - start_time, error_message="Execution failed")

    # Windows selectors cannot monitor anonymous pipes. Drain both independently
    # so a noisy stderr cannot block a process waiting to write stdout.
    buffers = [bytearray(), bytearray()]
    overflow, read_error = Event(), Event()

    def read_pipe(pipe: BinaryIO, buffer: bytearray) -> None:
        try:
            with pipe:
                while True:
                    chunk = pipe.read1(min(65536, max_bytes + 1 - len(buffer)))
                    if not chunk:
                        return
                    buffer.extend(chunk)
                    if len(buffer) > max_bytes:
                        overflow.set()
                        return
        except OSError:
            read_error.set()

    readers = [Thread(target=read_pipe, args=(pipe, buffer), daemon=True)
               for pipe, buffer in zip((proc.stdout, proc.stderr), buffers)]
    error = None
    timed_out = False
    deadline = start_time + timeout_seconds
    try:
        for reader in readers:
            reader.start()
        while True:
            if overflow.is_set():
                error = "Probe output exceeded the byte limit"
            elif read_error.is_set():
                error = "Failed to capture probe output"
            elif cancel_event is not None and cancel_event.is_set():
                error = "Probe cancelled"
            elif time.monotonic() >= deadline:
                timed_out = True
                error = f"Command timed out after {timeout_seconds:.1f} seconds"
            elif proc.poll() is not None and not any(reader.is_alive() for reader in readers):
                # A reader may have signalled failure between the checks above.
                if overflow.is_set() or read_error.is_set():
                    continue
                break
            else:
                overflow.wait(0.01)
                continue
            break
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        for reader in readers:
            if reader.is_alive():
                reader.join(timeout=0.1)
    stdout, stderr = (buf[:max_bytes].decode("utf-8", errors="replace") for buf in buffers)
    return CommandResult(args, -1 if error else proc.returncode, stdout, stderr,
                         time.monotonic() - start_time, timed_out=timed_out, error_message=error)


class Collector(Protocol):
    """Protocol for platform-specific hardware inventory and sensor collectors."""

    def collect_battery(self) -> dict[str, Any] | None:
        ...

    def collect_system(self) -> dict[str, Any]:
        ...

    def collect_memory(self) -> dict[str, Any]:
        ...

    def collect_storage(self) -> dict[str, Any]:
        ...

    def probe_host_specs(self) -> dict[str, Any]:
        ...

    def collect_snapshot(self, claims: dict[str, Any] | None = None) -> dict[str, Any]:
        ...
