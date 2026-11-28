# Copyright (C) 2025 AIDC-AI
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Modified from Pixelle-Video (https://github.com/ATH-MaaS/Pixelle-Video):
# Extracted from pixelle_video/services/video.py. Changes:
# - loguru replaced by standard logging; os_util dependency removed
# - ffmpeg/ffprobe binaries are injected explicitly (no PATH requirement)
# - audio duration probing no longer falls back to file-size estimation
# - concat filelist uses POSIX paths (Windows-safe); list can be kept in workdir
# - BGM: implemented fade_out, disabled amix normalization (normalize=0),
#   added support for videos without an audio stream
# - temp "_no_bgm" naming uses Path.with_name (works for any extension)
# - removed dead inline padding branch in merge_audio_video
# - added normalize_loudness (EBU R128 loudnorm) for final delivery
# - create_video_from_image defaults to 25 fps / 48 kHz audio

"""FFmpeg composition: image+audio segments, concatenation, BGM, loudness."""

import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import List, Literal, Optional

import ffmpeg

logger = logging.getLogger(__name__)


class VideoCompositor:
    """Synchronous video compositor built on ffmpeg-python.

    Args:
        ffmpeg_bin: path to ffmpeg executable (default: "ffmpeg" on PATH)
        ffprobe_bin: path to ffprobe executable (default: "ffprobe" on PATH)
        temp_dir: directory for intermediate files (default: system temp)
    """

    def __init__(
        self,
        ffmpeg_bin: str = "ffmpeg",
        ffprobe_bin: str = "ffprobe",
        temp_dir: Optional[str] = None,
    ):
        self.ffmpeg_bin = str(ffmpeg_bin)
        self.ffprobe_bin = str(ffprobe_bin)
        self.temp_dir = str(temp_dir) if temp_dir else None
        if self.temp_dir:
            os.makedirs(self.temp_dir, exist_ok=True)
        if not Path(self.ffmpeg_bin).is_file() and not shutil.which(self.ffmpeg_bin):
            raise RuntimeError(f"FFmpeg not found: {self.ffmpeg_bin}")
        if not Path(self.ffprobe_bin).is_file() and not shutil.which(self.ffprobe_bin):
            raise RuntimeError(f"ffprobe not found: {self.ffprobe_bin}")

    # ---------- helpers ----------

    def _run(self, stream) -> None:
        try:
            stream.overwrite_output().run(
                cmd=self.ffmpeg_bin, capture_stdout=True, capture_stderr=True
            )
        except ffmpeg.Error as e:
            msg = e.stderr.decode(errors="replace") if e.stderr else str(e)
            logger.error("FFmpeg error: %s", msg)
            raise RuntimeError(f"FFmpeg failed: {msg}") from e

    def probe(self, path: str) -> dict:
        return ffmpeg.probe(str(path), cmd=self.ffprobe_bin)

    def audio_duration(self, audio: str) -> float:
        """Probe audio duration; raise on failure (no size-based estimation)."""
        try:
            return float(self.probe(audio)["format"]["duration"])
        except Exception as e:
            raise RuntimeError(f"Cannot probe audio duration: {audio}: {e}") from e

    def video_duration(self, video: str) -> float:
        try:
            return float(self.probe(video)["format"]["duration"])
        except Exception as e:
            logger.warning("Failed to get video duration: %s", e)
            return 0.0

    def has_audio_stream(self, video: str) -> bool:
        try:
            probe = self.probe(video)
            return any(s["codec_type"] == "audio" for s in probe.get("streams", []))
        except Exception as e:
            logger.warning("Failed to probe audio streams: %s, assuming none", e)
            return False

    def _temp_path(self, prefix: str, name: str) -> str:
        unique = uuid.uuid4().hex[:8]
        filename = f"{prefix}_{unique}_{name}"
        if self.temp_dir:
            return os.path.join(self.temp_dir, filename)
        return os.path.join(tempfile.gettempdir(), filename)

    # ---------- image + audio -> segment ----------

    def create_video_from_image(
        self, image: str, audio: str, output: str, fps: int = 25
    ) -> str:
        """Static image + audio -> segment; video duration forced to audio duration."""
        duration = self.audio_duration(audio)
        input_image = ffmpeg.input(image, loop=1, framerate=fps)
        input_audio = ffmpeg.input(audio)
        self._run(
            ffmpeg.output(
                input_image, input_audio, output,
                t=duration,
                vcodec="libx264", acodec="aac",
                pix_fmt="yuv420p", audio_bitrate="192k", ar=48000,
                preset="medium", crf=23,
                **{"b:v": "2M"},
            )
        )
        logger.info("Segment created: %s (%.3fs)", output, duration)
        return output

    # ---------- concatenation ----------

    def concat_videos(
        self,
        videos: List[str],
        output: str,
        method: Literal["demuxer", "filter"] = "demuxer",
        bgm_path: Optional[str] = None,
        bgm_volume: float = 0.2,
        bgm_mode: Literal["once", "loop"] = "loop",
        fade_in: float = 0.0,
        fade_out: float = 0.0,
    ) -> str:
        if not videos:
            raise ValueError("Videos list cannot be empty")
        os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
        if len(videos) == 1 and not bgm_path:
            shutil.copy(videos[0], output)
            return output

        if bgm_path:
            temp_output = str(Path(output).with_name(Path(output).stem + "_no_bgm.mp4"))
            self._concat(videos, temp_output, method)
            self.add_bgm(
                temp_output, bgm_path, output,
                bgm_volume=bgm_volume, loop=(bgm_mode == "loop"),
                fade_in=fade_in, fade_out=fade_out,
            )
            if os.path.exists(temp_output):
                os.unlink(temp_output)
            return output
        return self._concat(videos, output, method)

    def _concat(self, videos: List[str], output: str, method: str) -> str:
        if method == "demuxer":
            return self._concat_demuxer(videos, output)
        return self._concat_filter(videos, output)

    def _concat_demuxer(self, videos: List[str], output: str) -> str:
        """concat demuxer, stream copy (requires identical encode params)."""
        if self.temp_dir:
            filelist = os.path.join(self.temp_dir, "concat_list.txt")
        else:
            fd, filelist = tempfile.mkstemp(suffix=".txt", prefix="ve_concat_")
            os.close(fd)
        with open(filelist, "w", encoding="utf-8") as f:
            for video in videos:
                # POSIX form keeps Windows drive paths safe for the demuxer.
                posix = Path(video).absolute().as_posix()
                escaped = posix.replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")
        try:
            self._run(
                ffmpeg.input(filelist, format="concat", safe=0).output(output, c="copy")
            )
            logger.info("Videos concatenated: %s", output)
            return output
        finally:
            if not self.temp_dir and os.path.exists(filelist):
                os.unlink(filelist)

    def _concat_filter(self, videos: List[str], output: str) -> str:
        """concat filter, re-encodes; every input must have an audio stream."""
        n = len(videos)
        stream_spec = "".join(f"[{i}:v][{i}:a]" for i in range(n))
        filter_complex = f"{stream_spec}concat=n={n}:v=1:a=1[v][a]"
        cmd = [self.ffmpeg_bin]
        for video in videos:
            cmd.extend(["-i", str(video)])
        cmd.extend(["-filter_complex", filter_complex, "-map", "[v]", "-map", "[a]", "-y", output])
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error("FFmpeg concat filter error: %s", result.stderr)
            raise RuntimeError(f"Failed to concatenate videos: {result.stderr}")
        logger.info("Videos concatenated (filter): %s", output)
        return output

    # ---------- audio/video merge with duration alignment ----------

    def merge_audio_video(
        self,
        video: str,
        audio: str,
        output: str,
        replace_audio: bool = True,
        audio_volume: float = 1.0,
        video_volume: float = 0.0,
        pad_strategy: str = "freeze",
        auto_adjust_duration: bool = True,
        duration_tolerance: float = 0.3,
    ) -> str:
        """Merge audio into video with three-stage duration alignment.

        video < audio -> pad (freeze last frame or black);
        video > audio + tolerance -> trim (stream copy);
        audio shorter than kept video -> apad silence.
        """
        video_duration = self.video_duration(video)
        audio_duration = self.audio_duration(audio)
        logger.info("Video %.2fs, audio %.2fs", video_duration, audio_duration)

        if auto_adjust_duration:
            diff = video_duration - audio_duration
            if diff < 0:
                video = self._pad_video_to_duration(video, audio_duration, pad_strategy)
                video_duration = audio_duration
            elif diff > duration_tolerance:
                video = self._trim_video_to_duration(video, audio_duration)
                video_duration = audio_duration

        target_duration = max(video_duration, audio_duration)
        input_video = ffmpeg.input(video)
        video_stream = input_video.video
        audio_stream = ffmpeg.input(audio).audio.filter("volume", audio_volume)
        if video_duration > audio_duration:
            audio_stream = audio_stream.filter("apad", whole_dur=target_duration)

        if self.has_audio_stream(video) and not replace_audio:
            audio_stream = ffmpeg.filter(
                [input_video.audio.filter("volume", video_volume), audio_stream],
                "amix", inputs=2, duration="longest", normalize=0,
            )
        self._run(
            ffmpeg.output(
                video_stream, audio_stream, output,
                vcodec="libx264", acodec="aac", audio_bitrate="192k", ar=48000,
            )
        )
        logger.info("Audio merged: %s", output)
        return output

    def _trim_video_to_duration(self, video: str, target: float) -> str:
        output = self._temp_path("trimmed", os.path.basename(video))
        kwargs = {"vcodec": "copy"}
        if self.has_audio_stream(video):
            kwargs["acodec"] = "copy"
        self._run(ffmpeg.input(video, t=target).output(output, **kwargs))
        return output

    def _pad_video_to_duration(self, video: str, target: float, pad_strategy: str = "freeze") -> str:
        pad_duration = target - self.video_duration(video)
        if pad_duration <= 0:
            return video
        output = self._temp_path("padded", os.path.basename(video))
        input_video = ffmpeg.input(video)
        if pad_strategy == "freeze":
            video_stream = input_video.video.filter(
                "tpad", stop_mode="clone", stop_duration=pad_duration
            )
        else:
            info = next(s for s in self.probe(video)["streams"] if s["codec_type"] == "video")
            fps_num, fps_den = map(int, info["r_frame_rate"].split("/"))
            fps = fps_num / fps_den if fps_den else 25
            black = ffmpeg.input(
                f"color=c=black:s={info['width']}x{info['height']}:r={fps}",
                f="lavfi", t=pad_duration,
            )
            video_stream = ffmpeg.concat(input_video.video, black.video, v=1, a=0)
        self._run(
            ffmpeg.output(video_stream, output, vcodec="libx264", preset="fast", crf=23)
        )
        return output

    # ---------- transparent overlay ----------

    def overlay_image_on_video(
        self, video: str, overlay_image: str, output: str, scale_mode: str = "contain"
    ) -> str:
        """Overlay a transparent PNG on video; output size = overlay size."""
        probe = self.probe(overlay_image)
        stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        ow, oh = int(stream["width"]), int(stream["height"])
        input_video = ffmpeg.input(video)
        if scale_mode == "contain":
            scaled = (
                input_video
                .filter("scale", ow, oh, force_original_aspect_ratio="decrease")
                .filter("pad", ow, oh, "(ow-iw)/2", "(oh-ih)/2", color="black")
            )
        elif scale_mode == "cover":
            scaled = (
                input_video
                .filter("scale", ow, oh, force_original_aspect_ratio="increase")
                .filter("crop", ow, oh)
            )
        else:
            scaled = input_video.filter("scale", ow, oh)
        overlaid = ffmpeg.overlay(scaled, ffmpeg.input(overlay_image))
        self._run(
            ffmpeg.output(
                overlaid, output,
                vcodec="libx264", pix_fmt="yuv420p", preset="medium", crf=23,
            )
        )
        logger.info("Overlay applied: %s", output)
        return output

    # ---------- background music ----------

    def add_bgm(
        self,
        video: str,
        bgm: str,
        output: str,
        bgm_volume: float = 0.3,
        loop: bool = True,
        fade_in: float = 0.0,
        fade_out: float = 0.0,
    ) -> str:
        """Mix BGM under the video audio; video stream copied (no re-encode).

        Fixes vs upstream: fade_out implemented; amix normalize=0 keeps the
        requested volume; silent videos get the BGM as their only track.
        """
        input_video = ffmpeg.input(video)
        bgm_audio = (
            ffmpeg.input(bgm, stream_loop=-1 if loop else 0)
            .audio.filter("volume", bgm_volume)
        )
        if fade_in > 0:
            bgm_audio = bgm_audio.filter("afade", type="in", duration=fade_in)
        if fade_out > 0:
            duration = self.video_duration(video)
            start = max(0.0, duration - fade_out)
            bgm_audio = bgm_audio.filter(
                "afade", type="out", start_time=start, duration=fade_out
            )

        if self.has_audio_stream(video):
            mixed = ffmpeg.filter(
                [input_video.audio, bgm_audio],
                "amix", inputs=2, duration="first", normalize=0,
            )
        else:
            mixed = bgm_audio.filter("atrim", duration=self.video_duration(video))
        self._run(
            ffmpeg.output(
                input_video.video, mixed, output,
                vcodec="copy", acodec="aac", audio_bitrate="192k", ar=48000,
                movflags="+faststart",
            )
        )
        logger.info("BGM added: %s", output)
        return output

    # ---------- loudness normalization ----------

    def normalize_loudness(
        self, video: str, output: str,
        i: float = -16.0, tp: float = -1.5, lra: float = 11.0,
    ) -> str:
        """EBU R128 loudnorm on the audio track only; video stream copied."""
        input_video = ffmpeg.input(video)
        audio = input_video.audio.filter("loudnorm", i=i, tp=tp, lra=lra)
        self._run(
            ffmpeg.output(
                input_video.video, audio, output,
                vcodec="copy", acodec="aac", audio_bitrate="192k", ar=48000,
                movflags="+faststart",
            )
        )
        logger.info("Loudness normalized (I=%s): %s", i, output)
        return output
