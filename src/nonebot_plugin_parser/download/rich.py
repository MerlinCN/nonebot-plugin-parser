from threading import RLock
from contextlib import contextmanager
from collections.abc import Iterator

from rich.console import Console
from rich.progress import (
    TaskID,
    Progress,
    BarColumn,
    TextColumn,
    DownloadColumn,
)


class DownloadProgressTask:
    """Handle for updating one download in the shared progress display."""

    __slots__ = ("_progress", "_task_id")

    def __init__(self, progress: Progress, task_id: TaskID) -> None:
        self._progress = progress
        self._task_id = task_id

    def advance(self, amount: int) -> None:
        """Advance the download by the given number of bytes."""
        self._progress.update(self._task_id, advance=amount)


class DownloadProgress:
    """Own the lifecycle of a progress display shared by concurrent downloads."""

    def __init__(
        self,
        *,
        console: Console | None = None,
        auto_refresh: bool = True,
    ) -> None:
        self._console = console
        self._auto_refresh = auto_refresh
        self._progress: Progress | None = None
        self._task_ids: set[TaskID] = set()
        self._lock = RLock()

    @property
    def active_task_count(self) -> int:
        """Return the number of downloads currently displayed."""
        with self._lock:
            return len(self._task_ids)

    @property
    def is_active(self) -> bool:
        """Return whether the shared progress display is running."""
        with self._lock:
            return self._progress is not None and self._progress.live.is_started

    @contextmanager
    def task(
        self,
        description: str,
        total: int | None = None,
    ) -> Iterator[DownloadProgressTask]:
        """Register one download and always release its progress state."""
        progress, task_id = self._add_task(description, total)
        try:
            yield DownloadProgressTask(progress, task_id)
        finally:
            self._remove_task(progress, task_id)

    def _create_progress(self) -> Progress:
        """Create a progress display for one download lifecycle."""
        return Progress(
            TextColumn("[bold blue]{task.description}", justify="right"),
            BarColumn(bar_width=None),
            "[progress.percentage]{task.percentage:>3.1f}%",
            "•",
            DownloadColumn(),
            console=self._console,
            auto_refresh=self._auto_refresh,
        )

    def _add_task(
        self,
        description: str,
        total: int | None,
    ) -> tuple[Progress, TaskID]:
        """Start a new display when registering the first task."""
        with self._lock:
            progress = self._progress
            if progress is None:
                progress = self._create_progress()
                try:
                    progress.start()
                except Exception:
                    if progress.live.is_started:
                        progress.stop()
                    raise
                self._progress = progress

            try:
                task_id = progress.add_task(description, total=total)
            except Exception:
                if not self._task_ids:
                    self._stop_progress(progress)
                raise

            self._task_ids.add(task_id)
            return progress, task_id

    def _remove_task(self, progress: Progress, task_id: TaskID) -> None:
        """Stop and discard the display after releasing its final task."""
        with self._lock:
            self._task_ids.remove(task_id)
            try:
                progress.remove_task(task_id)
            finally:
                if not self._task_ids:
                    self._stop_progress(progress)

    def _stop_progress(self, progress: Progress) -> None:
        """Stop and discard a completed progress display."""
        try:
            progress.stop()
        finally:
            self._progress = None


download_progress = DownloadProgress()
"""Progress display shared by all media downloads."""
