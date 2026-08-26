from pathlib import Path


async def test_gif_contents_are_merged(monkeypatch):
    """多个 GIF 类型媒体应生成一条合并转发消息。"""
    from nonebot_plugin_alconna.uniseg import Image, Reference, CustomNode, UniMessage

    from nonebot_plugin_parser.helper import UniHelper
    from nonebot_plugin_parser.parsers import Platform, ParseResult, VideoContent
    from nonebot_plugin_parser.parsers.data import MediaContent
    from nonebot_plugin_parser.parsers.task import PathTask
    from nonebot_plugin_parser.renders.default import DefaultRenderer

    async def path(name: str) -> Path:
        return Path(f"/tmp/{name}")

    monkeypatch.setattr("nonebot_plugin_parser.renders.base.pconfig.parser_need_forward_contents", True)
    contents: list[MediaContent] = [
        VideoContent(
            path_task=PathTask(path(f"live-{index}.mp4")),
            is_gif=True,
            gif_path=PathTask(path(f"live-{index}.gif")),
        )
        for index in range(2)
    ]
    renderer = DefaultRenderer(ParseResult(platform=Platform(name="test", display_name="测试"), contents=contents))
    original_construct_forward = UniHelper.construct_forward_message
    monkeypatch.setattr(
        UniHelper,
        "construct_forward_message",
        lambda segments: original_construct_forward(segments, user_id="test-bot"),
    )

    messages = [message async for message in renderer.render_contents()]

    assert len(messages) == 1
    reference = messages[0][Reference, 0]
    assert reference
    assert len(reference.children) == 2
    assert all(
        isinstance(node, CustomNode) and isinstance(node.content, UniMessage) and node.content.has(Image)
        for node in reference.children
    )


async def test_video_content_is_sent_directly(tmp_path: Path):
    """普通视频应继续作为独立视频消息发送。"""
    from nonebot_plugin_alconna.uniseg import Video, Reference

    from nonebot_plugin_parser.parsers import Platform, ParseResult, VideoContent
    from nonebot_plugin_parser.parsers.task import PathTask
    from nonebot_plugin_parser.renders.default import DefaultRenderer

    video_path = tmp_path / "video.mp4"
    video_path.write_bytes(b"video")

    async def path() -> Path:
        return video_path

    content = VideoContent(path_task=PathTask(path()))
    renderer = DefaultRenderer(ParseResult(platform=Platform(name="test", display_name="测试"), contents=[content]))

    messages = [message async for message in renderer.render_contents()]

    assert len(messages) == 1
    assert messages[0].has(Video)
    assert not messages[0].has(Reference)
