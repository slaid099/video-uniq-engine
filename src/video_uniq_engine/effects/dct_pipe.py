"""Streaming FFmpeg pipe for the DCT perturbation pre-pass.

Two processes surround a bounded producer/consumer queue: the first decodes to
raw ``rgb24``, the second encodes the perturbed frames back with the original
audio. A watchdog terminates both processes on a timeout, and every pipe is
closed and reaped on success, error and retry so no zombie or partial output
survives a failure.
"""

from __future__ import annotations

import contextlib
import queue
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import IO

import numpy as np

from video_uniq_engine.effects.dct_commands import (
    build_encode_command,
    build_extract_command,
)
from video_uniq_engine.effects.dct_math import perturb_frame
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.effect.models import DctPrepass

__all__ = ["run_dct_perturb"]

_QUEUE_SIZE = 4
_REAP_TIMEOUT = 30.0
_MIN_TIMEOUT = 60.0
_TIMEOUT_FACTOR = 10.0
_FRAME_TOLERANCE = 2


def run_dct_perturb(
    input_path: Path,
    output_path: Path,
    prepass: DctPrepass,
    *,
    timeout: float | None = None,
) -> None:
    """Run the DCT pre-pass, raising a retryable ``effect_failed`` on failure."""
    extract_cmd = build_extract_command(input_path, prepass)
    encode_cmd = build_encode_command(input_path, output_path, prepass)
    try:
        _run_pipe(output_path, prepass, extract_cmd, encode_cmd, timeout)
    except EngineError:
        output_path.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001 - every pipe failure is one engine error
        output_path.unlink(missing_ok=True)
        raise EngineError(
            "effect_failed",
            f"dct_perturb failed: {type(exc).__name__}: {exc}",
        ) from exc


def _run_pipe(
    output_path: Path,
    prepass: DctPrepass,
    extract_cmd: Sequence[str],
    encode_cmd: Sequence[str],
    timeout: float | None,
) -> None:
    """Own both processes, the producer thread and the bounded frame queue."""
    extract = _spawn(extract_cmd, stdout=subprocess.PIPE)
    try:
        encode = _spawn(encode_cmd, stdin=subprocess.PIPE)
    except BaseException:
        _terminate(extract)
        raise
    stop = threading.Event()
    timed_out = threading.Event()
    guard = threading.Timer(
        timeout if timeout is not None else _timeout_for(prepass),
        _expire,
        args=(extract, encode, timed_out),
    )
    guard.daemon = True
    guard.start()
    frames: queue.Queue[bytes | None] = queue.Queue(maxsize=_QUEUE_SIZE)
    read_errors: list[BaseException] = []
    producer = threading.Thread(
        target=_read_frames,
        args=(extract.stdout, prepass, frames, stop, read_errors),
        name="dct-perturb-extract",
        daemon=True,
    )
    producer.start()
    try:
        assert encode.stdin is not None
        processed = _consume(encode.stdin, frames, prepass, stop, timed_out)
    finally:
        guard.cancel()
        stop.set()
        _close(extract.stdout)
        _close(encode.stdin)
        extract_rc = _reap(extract)
        encode_rc = _reap(encode)
        producer.join(timeout=5.0)
    _verify(output_path, prepass, processed, timed_out, extract_rc, encode_rc, read_errors)


def _spawn(
    command: Sequence[str],
    *,
    stdout: int | None = None,
    stdin: int | None = None,
) -> subprocess.Popen[bytes]:
    """Spawn one binary process with its standard error discarded."""
    try:
        return subprocess.Popen(  # noqa: S603 - fixed argument list, no shell
            command,
            stdin=stdin,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise EngineError(
            "effect_failed",
            f"dct_perturb process failed to start: {exc}",
        ) from exc


def _read_frames(
    stdout: IO[bytes] | None,
    prepass: DctPrepass,
    frames: queue.Queue[bytes | None],
    stop: threading.Event,
    read_errors: list[BaseException],
) -> None:
    """Read fixed-size raw frames into the bounded queue until EOF or stop."""
    assert stdout is not None
    frame_size = prepass.width * prepass.height * 3
    try:
        while not stop.is_set():
            raw = stdout.read(frame_size)
            if not raw or len(raw) < frame_size:
                break
            _put(frames, raw, stop)
    except (OSError, ValueError) as exc:
        if not stop.is_set():
            read_errors.append(exc)
    finally:
        _put(frames, None, stop)


def _put(
    frames: queue.Queue[bytes | None],
    item: bytes | None,
    stop: threading.Event,
) -> None:
    """Put one queue item with backpressure until stored or stopped."""
    while not stop.is_set():
        if frames.full():
            stop.wait(0.05)
            continue
        frames.put_nowait(item)
        return


def _consume(
    encode_stdin: IO[bytes],
    frames: queue.Queue[bytes | None],
    prepass: DctPrepass,
    stop: threading.Event,
    timed_out: threading.Event,
) -> int:
    """Perturb every queued frame and write it to the encoder."""
    rng = np.random.default_rng(prepass.seed)
    write = encode_stdin.write
    processed = 0
    while True:
        try:
            raw = frames.get(timeout=1.0)
        except queue.Empty:
            if stop.is_set() or timed_out.is_set():
                break
            continue
        if raw is None:
            break
        frame = np.frombuffer(raw, dtype=np.uint8).reshape(
            prepass.height,
            prepass.width,
            3,
        )
        perturbed = perturb_frame(
            frame.astype(np.float32),
            prepass.block_size,
            prepass.strength,
            prepass.freq_threshold,
            rng,
        )
        try:
            write(perturbed.tobytes())
        except (BrokenPipeError, OSError):
            stop.set()
            break
        processed += 1
    return processed


def _verify(
    output_path: Path,
    prepass: DctPrepass,
    frames: int,
    timed_out: threading.Event,
    extract_rc: int | None,
    encode_rc: int | None,
    read_errors: Sequence[BaseException],
) -> None:
    """Fail explicitly when the pipe, timeout or output size is unusable."""
    if timed_out.is_set():
        raise EngineError(
            "effect_failed",
            f"dct_perturb timed out after {_timeout_for(prepass):.0f}s",
        )
    if read_errors:
        raise EngineError(
            "effect_failed",
            f"dct_perturb extract read failed: {read_errors[0]}",
        )
    if extract_rc != 0 or encode_rc != 0:
        raise EngineError(
            "effect_failed",
            f"dct_perturb pipe failed: extract rc={extract_rc}, encode rc={encode_rc}",
        )
    expected = round(prepass.video_duration * prepass.fps)
    if frames == 0 or (expected > 0 and frames < expected - _FRAME_TOLERANCE):
        raise EngineError(
            "effect_failed",
            f"dct_perturb produced {frames} frames, expected about {expected}",
        )
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise EngineError("effect_failed", "dct_perturb produced no output file")


def _expire(
    extract: subprocess.Popen[bytes],
    encode: subprocess.Popen[bytes],
    timed_out: threading.Event,
) -> None:
    """Terminate both processes when the watchdog expires."""
    timed_out.set()
    for process in (extract, encode):
        if process.poll() is None:
            process.terminate()


def _terminate(process: subprocess.Popen[bytes]) -> None:
    """Terminate one process and reap it so no zombie survives."""
    if process.poll() is None:
        process.terminate()
    _reap(process)


def _reap(process: subprocess.Popen[bytes]) -> int | None:
    """Wait for one process and kill it if it ignores termination."""
    try:
        return process.wait(timeout=_REAP_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.wait()


def _close(stream: IO[bytes] | None) -> None:
    """Close one pipe end, ignoring an already-broken pipe."""
    if stream is None:
        return
    with contextlib.suppress(OSError, ValueError):
        stream.close()


def _timeout_for(prepass: DctPrepass) -> float:
    """Return the watchdog limit for one pre-pass."""
    return max(_MIN_TIMEOUT, prepass.video_duration * _TIMEOUT_FACTOR)
