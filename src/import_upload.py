"""Prepare a new VideoBook task from a phone upload without contacting the video platform."""

import argparse
import json
import math
import shutil
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import imageio_ffmpeg

from asr_transcript import norm_id
from scraper import convert_srt_to_json, convert_vtt_to_json
from validate import require, validate_transcript, video_directory


def import_upload(url, title, *, video=None, subtitles=None, duration=None, root=None):
    parsed = urlsplit(url)
    require(parsed.scheme in ("http", "https") and parsed.hostname in {
        "www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be",
        "www.bilibili.com", "bilibili.com", "m.bilibili.com",
    }, "请提供原视频的 YouTube 或 B 站完整链接")
    vid = norm_id(url)
    target = video_directory(vid, root)
    require(not target.exists(), f"{vid} 已有任务，请检查进度，不覆盖原始素材")
    require(title.strip() and (video or subtitles), "请提供标题和 MP4 或 SRT/VTT 文件")
    record = {"source": "upload", "video_url": url, "video_id": vid, "title": title.strip()}
    if video:
        require(video.suffix.lower() == ".mp4" and video.is_file(), "需提供本地 MP4 文件")
        with closing(imageio_ffmpeg.read_frames(str(video.resolve()),
                     input_params=["-protocol_whitelist", "file,pipe"])) as frames:
            info = next(frames)
        require(subtitles or info.get("audio_codec"), "视频没有音轨，请附带字幕")
        duration = info["duration"]
        record["source_size"] = info["source_size"]
    require(duration and math.isfinite(duration) and duration > 0, "仅导入字幕时请提供实际视频时长（秒）")
    record["duration"] = duration
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / vid
        stage.mkdir()

        def write(name, data):
            (stage / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if subtitles:
            kind = subtitles.suffix.lower()
            require(kind in (".srt", ".vtt") and subtitles.is_file(), "字幕文件需为 SRT 或 VTT")
            original = stage / ("original" + kind)
            shutil.copyfile(subtitles, original)
            parse = convert_srt_to_json if kind == ".srt" else convert_vtt_to_json
            write("transcript.json", {**record, "chapters": [], "segments": parse(str(original))})
            validate_transcript(stage)
        else:
            # The ASR step reuses this metadata and the uploaded source for offline decoding.
            write("_info.json", {**record, "videobook_upload_url": url})
        if video:
            shutil.copyfile(video, stage / "video_source.mp4")
        write("acquisition.json", record)
        stage.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--title", required=True)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--subtitles", type=Path)
    parser.add_argument("--duration", type=float, help="original duration in seconds for subtitles alone")
    args = parser.parse_args()
    try:
        print(import_upload(**vars(args)))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
