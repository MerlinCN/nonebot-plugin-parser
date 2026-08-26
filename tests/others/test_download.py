from nonebot import logger


def test_generate_file_name():
    import random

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


def test_limited_size_dict():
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


async def test_download_progress_keeps_one_lifecycle_for_overlapping_tasks():
    """并发任务非后进先出结束时，进度条应由最后一个任务关闭。"""
    import asyncio
    from io import StringIO

    from rich.console import Console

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


def test_download_progress_cleans_up_failed_task():
    """下载任务异常退出时，进度条应清理任务和显示状态。"""
    from io import StringIO

    import pytest
    from rich.console import Console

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
