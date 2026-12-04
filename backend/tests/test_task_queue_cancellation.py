import asyncio

import pytest

from backend.services import task_queue


@pytest.mark.asyncio
async def test_cancel_queued_generation_skips_execution():
    task_queue.init_queue(force=True)

    running_started = asyncio.Event()
    release_running = asyncio.Event()
    queued_ran = asyncio.Event()

    async def running_job():
        running_started.set()
        await release_running.wait()

    async def queued_job():
        queued_ran.set()

    task_queue.enqueue_generation("gen-running", running_job())
    await asyncio.wait_for(running_started.wait(), timeout=1)

    task_queue.enqueue_generation("gen-queued", queued_job())
    assert task_queue.cancel_generation("gen-queued") == "queued"

    release_running.set()
    await asyncio.sleep(0.1)

    assert not queued_ran.is_set()


@pytest.mark.asyncio
async def test_cancel_running_generation_asks_it_to_stop():
    """The job is asked to stop, not torn down: its thread has to finish first."""
    task_queue.init_queue(force=True)

    running_started = asyncio.Event()
    stop_seen = asyncio.Event()

    async def running_job():
        running_started.set()
        while not task_queue.is_stop_requested("gen-running"):
            await asyncio.sleep(0.01)
        stop_seen.set()

    task_queue.enqueue_generation("gen-running", running_job())
    await asyncio.wait_for(running_started.wait(), timeout=1)

    assert task_queue.cancel_generation("gen-running") == "running"
    await asyncio.wait_for(stop_seen.wait(), timeout=1)

    # The worker clears the request once the job is over, so a later
    # generation with the same id does not inherit it.
    await asyncio.sleep(0.05)
    assert task_queue.is_stop_requested("gen-running") is False


@pytest.mark.asyncio
async def test_a_stop_request_does_not_touch_a_queued_generation():
    task_queue.init_queue(force=True)

    running_started = asyncio.Event()
    release_running = asyncio.Event()
    queued_ran = asyncio.Event()

    async def running_job():
        running_started.set()
        await release_running.wait()

    async def queued_job():
        queued_ran.set()

    task_queue.enqueue_generation("gen-running", running_job())
    await asyncio.wait_for(running_started.wait(), timeout=1)
    task_queue.enqueue_generation("gen-queued", queued_job())

    assert task_queue.cancel_generation("gen-queued") == "queued"

    release_running.set()
    await asyncio.sleep(0.1)

    assert not queued_ran.is_set()
    assert task_queue.is_stop_requested("gen-queued") is False
