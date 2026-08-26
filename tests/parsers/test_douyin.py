import asyncio
from pathlib import Path

import httpx
import pytest
from nonebot import logger


@pytest.mark.asyncio
async def test_common_video():
    """测试普通视频"""
    from nonebot_plugin_parser.parsers import DouyinParser
    from nonebot_plugin_parser.exception import DownloadException

    parser = DouyinParser()

    common_urls = [
        "https://v.douyin.com/_2ljF4AmKL8/",
        "https://www.douyin.com/video/7521023890996514083",
    ]

    async def test_parse(url: str) -> None:
        logger.info(f"{url} | 开始解析抖音视频")
        keyword, searched = parser.search_url(url)
        assert searched, "无法匹配 URL"

        result = await parser.parse(keyword, searched)
        logger.debug(f"{url} | 解析结果: \n{result}")

        # assert result.title, "标题为空"

        assert result.author, "作者为空"
        assert result.author.avatar, "作者头像不存在"
        assert await result.author.avatar.get(), "头像为空"
        assert result.text, "内容为空"
        assert result.video, "视频内容为空"

        video_path = await result.video.path_task.get()

        assert video_path.exists(), "视频不存在"
        logger.success(f"{url} | 抖音视频解析成功")

    for url in common_urls:
        try:
            await test_parse(url)
        except DownloadException:
            pytest.skip("抖音视频下载失败, 随机到的 cdn 过期")


@pytest.mark.asyncio
async def test_old_video():
    """老视频，网页打开会重定向到 m.ixigua.com"""

    # from nonebot_plugin_parser.parsers.douyin import DouYin

    # parser = DouYin()
    # # 该作品已删除，暂时忽略
    # url = "https://v.douyin.com/iUrHrruH"
    # logger.info(f"开始解析抖音西瓜视频 {url}")
    # video_info = await parser.parse_share_url(url)
    # logger.debug(f"title: {video_info.title}")
    # assert video_info.title
    # logger.debug(f"author: {video_info.author}")
    # assert video_info.author
    # logger.debug(f"cover_url: {video_info.cover_url}")
    # assert video_info.cover_url
    # logger.debug(f"video_url: {video_info.video_url}")
    # assert video_info.video_url
    # logger.success(f"抖音西瓜视频解析成功 {url}")


@pytest.mark.asyncio
async def test_note():
    """测试普通图文"""
    from nonebot_plugin_parser.parsers import DouyinParser
    from nonebot_plugin_parser.exception import DownloadException

    parser = DouyinParser()

    note_urls = [
        "https://www.douyin.com/note/7469411074119322899",
        "https://v.douyin.com/iP6Uu1Kh",
    ]

    async def test_parse(url: str) -> None:
        logger.info(f"{url} | 开始解析抖音图文")
        keyword, searched = parser.search_url(url)
        assert searched, "无法匹配 URL"

        result = await parser.parse(keyword, searched)
        logger.debug(f"{url} | 解析结果: \n{result}")
        # assert result.title, "标题为空"
        assert result.author, "作者为空"
        assert result.text, "内容为空"
        if img_contents := result.img_contents:
            for img_content in img_contents:
                # 容易失败，使用 safe_get
                await img_content.path_task.safe_get()
        logger.success(f"{url} | 抖音图文解析成功")

    for url in note_urls:
        try:
            await test_parse(url)
        except DownloadException:
            pytest.skip("抖音 note 下载失败")


@pytest.mark.asyncio
async def test_slides():
    """测试普通抖音图集。"""
    from nonebot_plugin_parser.parsers import DouyinParser

    parser = DouyinParser()

    static_image_url = "https://www.douyin.com/note/7450744229229235491"
    logger.info(f"开始解析抖音静态图集 {static_image_url}")
    keyword, searched = parser.search_url(static_image_url)
    assert searched, "无法匹配 URL"
    result = await parser.parse(keyword, searched)
    logger.debug(f"{static_image_url} | 解析结果: \n{result}")
    # assert result.title, "标题为空"
    assert result.text, "内容为空"
    img_contents = result.img_contents
    assert img_contents, "图片内容为空"
    for img_content in img_contents:
        # 容易失败，使用 safe_get
        await img_content.path_task.safe_get()
    logger.success(f"抖音静态图集解析成功 {static_image_url}")


async def test_live_photo_contents(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Live Photo 应建模为可合并的 GIF 内容，且不重复添加静态封面。"""
    from nonebot_plugin_parser.parsers import DouyinParser
    from nonebot_plugin_parser.download import downloader

    fixture_path = Path(__file__).with_name("douyin_live_photo.json")
    response_content = fixture_path.read_bytes()
    downloaded_images: list[str] = []
    downloaded_videos: list[str] = []

    async def request(
        client: httpx.AsyncClient,
        url: str,
        **kwargs: object,
    ) -> httpx.Response:
        """返回固定的抖音作品详情。"""
        del client, kwargs
        return httpx.Response(200, content=response_content, request=httpx.Request("GET", url))

    async def download_image(
        url: str,
        *,
        img_name: str | None = None,
        ext_headers: dict[str, str] | None = None,
    ) -> Path:
        """记录图片下载并返回测试路径。"""
        del ext_headers
        downloaded_images.append(url)
        return tmp_path / f"{img_name or len(downloaded_images)}.jpg"

    def download_video(
        url: str,
        *,
        video_name: str | None = None,
        ext_headers: dict[str, str] | None = None,
    ) -> asyncio.Task[Path]:
        """记录视频下载并返回测试任务。"""
        del ext_headers
        downloaded_videos.append(url)

        async def download() -> Path:
            return tmp_path / f"{video_name or len(downloaded_videos)}.mp4"

        return asyncio.create_task(download())

    async def convert_gif(video_path: Path) -> Path:
        """返回转换后的 GIF 测试路径。"""
        return video_path.with_suffix(".gif")

    monkeypatch.setattr(httpx.AsyncClient, "get", request)
    monkeypatch.setattr(downloader, "download_img", download_image)
    monkeypatch.setattr(downloader, "download_video", download_video)
    monkeypatch.setattr("nonebot_plugin_parser.utils.convert_video_to_gif", convert_gif)

    result = await DouyinParser().parse_aweme("7632899651956323685")
    await asyncio.gather(*(content.gif_path.get() for content in result.video_contents if content.gif_path))
    await result.ensure_downloads_complete(suppress_errors=False)

    expected_covers = {"https://example.com/avatar.jpg", *[f"https://example.com/cover-{i}.jpg" for i in range(1, 12)]}
    expected_videos = {
        f"https://aweme.snssdk.com/aweme/v1/play/?video_id=live-photo-{i}&ratio=1080p&line=0" for i in range(1, 12)
    }

    assert len(result.contents) == 11
    assert result.img_contents == []
    assert all(content.is_gif for content in result.video_contents)
    assert all(content.cover and content.gif_path for content in result.video_contents)
    assert set(downloaded_images) == expected_covers
    assert set(downloaded_videos) == expected_videos


async def test_non_original_music_keeps_video(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """非原声音乐不应导致普通视频被丢弃。"""
    from nonebot_plugin_parser.parsers import DouyinParser
    from nonebot_plugin_parser.download import downloader
    from nonebot_plugin_parser.parsers.douyin.aweme import (
        Addr,
        Aweme,
        Music,
        Video,
        Author,
        UrlList,
        Response,
        ShareInfo,
        MusicPlayUrl,
    )

    async def request(
        client: httpx.AsyncClient,
        url: str,
        **kwargs: object,
    ) -> httpx.Response:
        """返回可供解析器读取的空响应体。"""
        del client, kwargs
        return httpx.Response(200, content=b"{}", request=httpx.Request("GET", url))

    async def download_image(
        url: str,
        *,
        img_name: str | None = None,
        ext_headers: dict[str, str] | None = None,
    ) -> Path:
        """返回图片测试路径。"""
        del url, ext_headers
        return tmp_path / f"{img_name or 'image'}.jpg"

    async def download_audio(
        url: str,
        *,
        audio_name: str | None = None,
        ext_headers: dict[str, str] | None = None,
    ) -> Path:
        """返回音频测试路径。"""
        del url, ext_headers
        return tmp_path / f"{audio_name or 'audio'}.mp3"

    async def download_video(
        url: str,
        *,
        video_name: str | None = None,
        ext_headers: dict[str, str] | None = None,
    ) -> Path:
        """返回视频测试路径。"""
        del url, ext_headers
        return tmp_path / f"{video_name or 'video'}.mp4"

    aweme = Aweme(
        aweme_id="video-with-music",
        author=Author(
            uid="author",
            nickname="author",
            avatar_thumb=UrlList(url_list=["https://example.com/avatar.jpg"]),
        ),
        share_info=ShareInfo(share_desc="title", share_desc_info="#title#description"),
        create_time=0,
        share_url="https://www.douyin.com/video/video-with-music",
        music=Music(
            duration=10,
            mid="music",
            play_url=MusicPlayUrl(uri="https://example.com/music.mp3"),
            extra="{}",
            is_original_sound=False,
        ),
        video=Video(
            cover=UrlList(url_list=["https://example.com/cover.jpg"]),
            duration=10_000,
            play_addr=Addr(uri="ordinary-video"),
        ),
    )

    class FakeDecoder:
        """返回固定作品数据的测试解码器。"""

        @staticmethod
        def decode(content: bytes) -> Response:
            return Response(aweme_detail=aweme)

    monkeypatch.setattr(httpx.AsyncClient, "get", request)
    monkeypatch.setattr(downloader, "download_img", download_image)
    monkeypatch.setattr(downloader, "download_audio", download_audio)
    monkeypatch.setattr(downloader, "download_video", download_video)
    monkeypatch.setattr("nonebot_plugin_parser.parsers.douyin.decoder", FakeDecoder())

    result = await DouyinParser().parse_aweme("video-with-music")
    await result.ensure_downloads_complete(suppress_errors=False)

    assert len(result.audio_contents) == 1
    assert len(result.video_contents) == 1
    assert not result.video_contents[0].is_gif
    assert len(result.contents) == 2
