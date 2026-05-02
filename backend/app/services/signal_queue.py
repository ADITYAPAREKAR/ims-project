"""
Signal Queue — In-Memory Async Buffer (Backpressure)
Assignment requirement:
  - Handle bursts of up to 10,000 signals/sec
  - System must NOT crash if persistence layer is slow

asyncio.Queue buffers signals between HTTP handler and DB workers.
"""

import asyncio
import logging
from app.models.signal import SignalIngest

logger = logging.getLogger(__name__)

MAX_QUEUE_SIZE = 50_000
WORKER_COUNT   = 5
MAX_RETRIES    = 3


class SignalQueue:

    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=MAX_QUEUE_SIZE)
        self._workers: list        = []
        self._running: bool        = False
        self._processed: int       = 0
        self._dropped: int         = 0

    async def start(self, processor_fn):
        self._running = True
        self._workers = [
            asyncio.create_task(
                self._worker(i, processor_fn),
                name=f"signal-worker-{i}"
            )
            for i in range(WORKER_COUNT)
        ]
        logger.info(f"[QUEUE] Started {WORKER_COUNT} workers. Max buffer: {MAX_QUEUE_SIZE:,}")

    async def stop(self):
        self._running = False
        for _ in self._workers:
            await self._queue.put(None)
        await asyncio.gather(*self._workers, return_exceptions=True)
        logger.info(f"[QUEUE] Stopped. Processed: {self._processed}, Dropped: {self._dropped}")

    async def enqueue(self, signal: SignalIngest) -> bool:
        try:
            self._queue.put_nowait(signal)
            return True
        except asyncio.QueueFull:
            self._dropped += 1
            logger.warning(
                f"[QUEUE] Queue full. Signal dropped for {signal.component_id}. "
                f"Total dropped: {self._dropped}"
            )
            return False

    @property
    def size(self) -> int:
        return self._queue.qsize()

    @property
    def processed(self) -> int:
        return self._processed

    async def _worker(self, worker_id: int, processor_fn):
        logger.info(f"[WORKER-{worker_id}] Started")
        while self._running:
            try:
                signal = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                if signal is None:
                    break
                for attempt in range(1, MAX_RETRIES + 1):
                    try:
                        await processor_fn(signal)
                        self._processed += 1
                        self._queue.task_done()
                        break
                    except Exception as e:
                        if attempt == MAX_RETRIES:
                            logger.error(
                                f"[WORKER-{worker_id}] Failed after {MAX_RETRIES} "
                                f"retries for {signal.component_id}: {e}"
                            )
                            self._queue.task_done()
                        else:
                            wait = 0.1 * (2 ** attempt)
                            logger.warning(
                                f"[WORKER-{worker_id}] Attempt {attempt} failed. "
                                f"Retrying in {wait:.1f}s"
                            )
                            await asyncio.sleep(wait)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"[WORKER-{worker_id}] Unexpected error: {e}")
        logger.info(f"[WORKER-{worker_id}] Stopped")


signal_queue = SignalQueue()