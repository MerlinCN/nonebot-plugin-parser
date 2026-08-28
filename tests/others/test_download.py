import random
import asyncio
from io import StringIO

import pytest
from nonebot import logger
from rich.console import Console
from rich.progress import Progress


def test_generate_file_name() -> None:
    from nonebot_plugin_parser.utils import generate_file_name

    suffix_lst = [
        ".jpg",
        ".png",
        ".gif",
        ".webp",
        ".jpeg",
        ".bmp",
        ".tiff",
        ".ico",
        ".svg",
        ".heic",
        ".heif",
    ]
    # 测试 100 个链接
    for i in range(20):
        url = f"https://www.google.com/test{i}{random.choice(suffix_lst)}"
        file_name = generate_file_name(url)
        new_file_name = generate_file_name(url)
        assert file_name == new_file_name
        logger.info(f"{url}: {file_name}")


def test_limited_size_dict() -> None:
    from nonebot_plugin_parser.download.ytdlp import LimitedSizeDict

    limited_size_dict = LimitedSizeDict()
    for i in range(20):
        limited_size_dict[f"test{i}"] = f"test{i}"
    assert len(limited_size_dict) == 20
    for i in range(20):
        assert limited_size_dict[f"test{i}"] == f"test{i}"
    for i in range(20, 30):
        limited_size_dict[f"test{i}"] = f"test{i}"
    assert len(limited_size_dict) == 20


async def test_download_progress_keeps_one_lifecycle_for_overlapping_tasks() -> None:
    """并发任务非后进先出结束时，进度条应由最后一个任务关闭。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )
    first_started = asyncio.Event()
    second_started = asyncio.Event()
    release_first = asyncio.Event()
    release_second = asyncio.Event()

    async def run_download(
        description: str,
        started: asyncio.Event,
        release: asyncio.Event,
    ) -> None:
        """模拟一个可控制结束顺序的异步下载任务。"""
        with progress.task(description, 10) as task:
            task.advance(10)
            started.set()
            await release.wait()

    first = asyncio.create_task(run_download("first", first_started, release_first))
    await first_started.wait()
    second = asyncio.create_task(run_download("second", second_started, release_second))
    await second_started.wait()

    assert progress.is_active
    assert progress.active_task_count == 2

    release_first.set()
    await first

    assert progress.is_active
    assert progress.active_task_count == 1

    release_second.set()
    await second

    assert not progress.is_active
    assert progress.active_task_count == 0


def test_download_progress_cleans_up_failed_task() -> None:
    """下载任务异常退出时，进度条应清理任务和显示状态。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )

    with pytest.raises(RuntimeError, match="download failed"):
        with progress.task("failed", 10):
            raise RuntimeError("download failed")

    assert not progress.is_active
    assert progress.active_task_count == 0


def test_download_progress_starts_a_new_lifecycle_after_nested_live() -> None:
    """嵌套显示结束后再次下载时，应使用新的进度条生命周期。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    console = Console(file=StringIO(), force_terminal=True)
    outer = Progress(console=console, auto_refresh=False)
    download = DownloadProgress(console=console, auto_refresh=False)

    outer.start()
    with download.task("first", 10) as task:
        task.advance(10)
    outer.stop()

    with download.task("second", 10) as task:
        task.advance(10)

    assert not download.is_active
    assert download.active_task_count == 0


def test_download_progress_cleans_up_when_add_task_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """添加首个任务失败时，进度条应恢复为空闲状态。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    def fail_to_add_task(
        self: Progress,
        description: str,
        start: bool = True,
        total: float | None = 100.0,
        completed: int = 0,
        visible: bool = True,
        **fields: object,
    ) -> int:
        """模拟 Rich 无法添加下载任务。"""
        raise RuntimeError("add task failed")

    monkeypatch.setattr(Progress, "add_task", fail_to_add_task)
    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )

    with pytest.raises(RuntimeError, match="add task failed"):
        with progress.task("failed", 10):
            pass

    assert not progress.is_active
    assert progress.active_task_count == 0


def test_download_progress_supports_consecutive_lifecycles() -> None:
    """连续下载生命周期应各自正常启动并完整清理。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )

    for description in ("first", "second"):
        with progress.task(description, 10) as task:
            task.advance(10)
            assert progress.is_active
            assert progress.active_task_count == 1

        assert not progress.is_active
        assert progress.active_task_count == 0


def test_download_progress_cleans_up_when_start_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """启动新生命周期失败时，进度条应恢复为空闲状态。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    def fail_to_start(self: Progress, refresh: bool = False) -> None:
        """模拟 Rich 无法启动进度条。"""
        raise RuntimeError("start failed")

    monkeypatch.setattr(Progress, "start", fail_to_start)
    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )

    with pytest.raises(RuntimeError, match="start failed"):
        with progress.task("failed", 10):
            pass

    assert not progress.is_active
    assert progress.active_task_count == 0


async def test_download_progress_supports_overlapping_tasks_after_restart() -> None:
    """第二轮生命周期中的重叠任务应继续共享同一个进度条。"""
    from nonebot_plugin_parser.download.rich import DownloadProgress

    progress = DownloadProgress(
        console=Console(file=StringIO(), force_terminal=True),
        auto_refresh=False,
    )
    with progress.task("previous", 10) as task:
        task.advance(10)

    first_started = asyncio.Event()
    second_started = asyncio.Event()
    release = asyncio.Event()

    async def run_download(description: str, started: asyncio.Event) -> None:
        """运行一个等待统一释放的模拟下载任务。"""
        with progress.task(description, 10) as task:
            task.advance(10)
            started.set()
            await release.wait()

    first = asyncio.create_task(run_download("first", first_started))
    await first_started.wait()
    second = asyncio.create_task(run_download("second", second_started))
    await second_started.wait()

    assert progress.is_active
    assert progress.active_task_count == 2

    release.set()
    await asyncio.gather(first, second)

    assert not progress.is_active
    assert progress.active_task_count == 0
