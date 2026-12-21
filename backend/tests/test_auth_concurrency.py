"""Tests for bounded off-loop Argon2id password hashing and verification (P1)."""

from __future__ import annotations

import asyncio
import time

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.security import (
    hash_password,
    hash_password_async,
    needs_rehash,
    needs_rehash_async,
    verify_password,
    verify_password_async,
)


def test_auth_password_hash_concurrency_validation() -> None:
    """AUTH_PASSWORD_HASH_CONCURRENCY must be >= 1."""
    cfg = Settings(_env_file=None, AUTH_PASSWORD_HASH_CONCURRENCY=4)  # type: ignore[call-arg]
    assert cfg.AUTH_PASSWORD_HASH_CONCURRENCY == 4
    with pytest.raises(ValidationError, match="AUTH_PASSWORD_HASH_CONCURRENCY"):
        Settings(_env_file=None, AUTH_PASSWORD_HASH_CONCURRENCY=0)  # type: ignore[call-arg]


@pytest.mark.asyncio
async def test_async_and_sync_password_helpers_interoperate() -> None:
    """Hashes produced sync/async verify identically in both directions."""
    pw = "StrongPass!2026"
    sync_hash = hash_password(pw)
    async_hash = await hash_password_async(pw)

    assert await verify_password_async(pw, sync_hash) is True
    assert await verify_password_async("wrong-pass", sync_hash) is False
    assert verify_password(pw, async_hash) is True
    assert verify_password("wrong-pass", async_hash) is False
    assert await needs_rehash_async(async_hash) == needs_rehash(async_hash)


@pytest.mark.asyncio
async def test_verify_password_burst_does_not_block_event_loop() -> None:
    """Concurrent Argon2id verifications leave the asyncio event loop responsive."""
    pw = "BurstCheck!2026"
    pw_hash = await hash_password_async(pw)
    max_loop_lag_ms = 0.0
    done = asyncio.Event()

    async def _probe_loop() -> None:
        nonlocal max_loop_lag_ms
        while not done.is_set():
            t0 = time.perf_counter()
            await asyncio.sleep(0.01)
            lag_ms = (time.perf_counter() - t0 - 0.01) * 1000.0
            if lag_ms > max_loop_lag_ms:
                max_loop_lag_ms = lag_ms

    probe_task = asyncio.create_task(_probe_loop())
    try:
        results = await asyncio.gather(
            *[verify_password_async(pw, pw_hash) for _ in range(8)]
        )
    finally:
        done.set()
        await probe_task

    assert all(results)
    # Sync Argon2id on 8 calls would freeze the loop for hundreds/thousands of ms;
    # running off-loop keeps timer jitter far lower.
    assert max_loop_lag_ms < 250.0


@pytest.mark.asyncio
async def test_password_hash_semaphore_bounds_concurrency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simultaneous calls respect AUTH_PASSWORD_HASH_CONCURRENCY bound."""
    monkeypatch.setattr(
        "backend.app.core.security.get_settings",
        lambda: Settings(_env_file=None, AUTH_PASSWORD_HASH_CONCURRENCY=2),  # type: ignore[call-arg]
    )

    in_flight = 0
    peak_in_flight = 0

    def _slow_verify(_pw: str, _hash: str) -> bool:
        nonlocal in_flight, peak_in_flight
        in_flight += 1
        if in_flight > peak_in_flight:
            peak_in_flight = in_flight
        time.sleep(0.03)
        in_flight -= 1
        return True

    monkeypatch.setattr("backend.app.core.security.verify_password", _slow_verify)

    results = await asyncio.gather(*[verify_password_async("p", "h") for _ in range(6)])
    assert all(results)
    assert peak_in_flight <= 2
