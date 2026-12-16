import json
import os
from typing import Any

import ffmpeg
from assemblyline_v4_service.common.base import ServiceBase
from assemblyline_v4_service.common.request import ServiceRequest
from assemblyline_v4_service.common.result import (
    BODY_FORMAT,
    Heuristic,
    Result,
    ResultImageSection,
    ResultSection,
)
from typing_extensions import override


class MediaParser(ServiceBase):
    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(config)

        self.file_result: Result = Result()
        self.video_file = {}

    @override
    def execute(self, request: ServiceRequest) -> None:
        """
        Takes the ServiceRequest sent by the Assemblyline Dispatcher and process the file if possible.

        :param request: The ServiceRequest object sent by the Dispatcher containing the file to be analysed
        as well as extra metadata about the file and the submission in general.
        :return: This function returns nothing as results are directly added to request.result.
        """

        try:
            self.video_file: dict[Any, Any] = ffmpeg.probe(request.file_path)
            _type = None
            for s in self.video_file.get("streams", []):
                if s.get("codec_type", "") == "video":
                    _type = "video"
                    break
            if _type is None:
                _type = "audio"

        except ffmpeg.Error as e:
            self.log.exception(f"EXCEPTION DURING FFPROBE WITH ERR: {e}")
            _ = ResultSection(
                title_text="Invalid data found when processing input.",
                body=json.dumps(
                    {
                        "Description": Heuristic(1).description,
                        "File Hash": request.sha256,
                    }
                ),
                body_format=BODY_FORMAT.KEY_VALUE,
                parent=self.file_result,
                heuristic=Heuristic(1),
            )

            request.result = self.file_result
            return

        self.parse_metadata(file_name=request.file_name)
        self.parse_streams()
        if _type == "video":
            self.create_thumbnails(request=request)

        if self.file_result.sections:
            request.result = self.file_result
            return
        else:
            return

    def create_thumbnails(self, request: ServiceRequest) -> None:
        """
        Parse the provided file and create 10 thumbnails if possible. In case the provided file does not contain
        any video streams, the function logs that it failed creating any thumbnails and returns.

        :return: This function returns nothing as results are directly added to self.file_result.
        """
        res: ResultImageSection = ResultImageSection(
            request=request, parent=self.file_result, title_text="Extracted Frames"
        )
        in_file: ffmpeg.nodes.FilterableStream = ffmpeg.input(request.file_path)
        try:
            in_file.filter("select", "gt(scene,0.4)").output(
                f"{self.working_directory}/out%02d.jpg", frames=10, vsync="vfr"
            ).run()

            for image in os.listdir(self.working_directory):
                _ = res.add_image(
                    f"{self.working_directory}/{image}",
                    name=image,
                    description="Extracted frame",
                )
                _ = request.add_supplementary(
                    f"{self.working_directory}/{image}",
                    image,
                    description="Extracted frame",
                )
        except ffmpeg.Error:
            self.log.error(f"Failed creating thumbnails for '{request.file_name}'")

    def parse_metadata(self, file_name: str) -> None:
        """
        Parse base metadata from file provided through FFMPEG Probe. This function does not
        parse the individual streams.

        :return: This function returns nothing as results are directly added to self.file_result.
        """
        _metadata: dict[Any, Any] = self.video_file.get("format", {})

        if len(_metadata) == 0:
            return

        res: ResultSection = ResultSection(
            title_text="Media File Format Info",
            body_format=BODY_FORMAT.KEY_VALUE,
            parent=self.file_result,
            body=json.dumps(
                {
                    "Filename": file_name,
                    "Number of Streams": _metadata.get("nb_streams"),
                    "Number of Programs": _metadata.get("nb_programs"),
                    "Format Name(s)": _metadata.get("format_name"),
                    "Format Long Name": _metadata.get("format_long_name"),
                    "Start Time": _metadata.get("start_time"),
                    "Duration": _metadata.get("duration"),
                    "Bit Rate": _metadata.get("bit_rate"),
                    "Probe Score (FFMPEG certainty of correct file format)": f"{_metadata.get('probe_score')}/100%",
                }
            ),
        )

        if len(_metadata.get("tags", {})) > 0:
            _tags: dict[str, str] = _metadata.get("tags", {})
            _ = ResultSection(
                title_text="Metadata",
                parent=res,
                body_format=BODY_FORMAT.KEY_VALUE,
                body=json.dumps(
                    {
                        "Major Brand": _tags.get("major_brand"),
                        "Minor Version": _tags.get("minor_version"),
                        "Compatible Brands": _tags.get("compatible_brands"),
                        "Title": _tags.get("title"),
                        "Comment": _tags.get("comment"),
                        "Artist": _tags.get("artist"),
                        "Encoder": _tags.get("encoder"),
                        "Creation Time": _tags.get("creation_time"),
                    }
                ),
            )

        return

    def parse_streams(self) -> None:
        """
        Parse the available streams within the submitted file for metadata information.
        :return: This function returns nothing as results are directly added to self.file_result.
        """
        _streams: list = self.video_file.get("streams", [])

        if len(_streams) == 0:
            return

        res: ResultSection = ResultSection(
            title_text="Embedded Streams in Media File", parent=self.file_result
        )

        for s in _streams:
            if s.get("codec_type", "") == "video":
                sub_res: ResultSection = ResultSection(
                    title_text=f"Stream: {s.get('index')}",
                    body_format=BODY_FORMAT.KEY_VALUE,
                    parent=res,
                    body=json.dumps(
                        {
                            "Codec Name": s.get("codec_name"),
                            "Codec Long Name": s.get("codec_long_name"),
                            "Codec Type": s.get("codec_type"),
                            "Codec Tag String": s.get("codec_tag_string"),
                            "Profile": s.get("profile"),
                            "Width": s.get("width"),
                            "Height": s.get("height"),
                            "Coded Width": s.get("coded_width"),
                            "Coded Height": s.get("coded_height"),
                            "Has Closed Captions": s.get("closed_captions") == 1,
                            "Has Film Grain": s.get("film_grain") == 1,
                            "Pix Fmt": s.get("pix_fmt"),
                            "Color Range": s.get("color_range"),
                            "Color Space": s.get("color_space"),
                            "Chroma Location": s.get("chrome_location"),
                            "Field Order": s.get("field_order"),
                            "References": s.get("refs"),
                            "Is AVC": s.get("is_avc"),
                            "Extra Data Size": s.get("extradata_size"),
                            "Sample Aspect Ratio": s.get("sample_aspect_ratio"),
                            "Display Aspect Ratio": s.get("display_aspect_ratio"),
                        }
                    ),
                )

            if s.get("codec_type") == "audio":
                sub_res: ResultSection = ResultSection(
                    title_text=f"Stream: {s.get('index')}",
                    body_format=BODY_FORMAT.KEY_VALUE,
                    parent=res,
                    body=json.dumps(
                        {
                            "Codec Name": s.get("codec_name"),
                            "Codec Long Name": s.get("codec_long_name"),
                            "Codec Type": s.get("codec_type"),
                            "Codec Tag String": s.get("codec_tag_string"),
                            "Profile": s.get("profile"),
                            "Sample Rate": s.get("sample_rate"),
                            "Number of Channels": s.get("channels"),
                            "Channel Layout": s.get("channel_layout"),
                            "ID": s.get("id"),
                            "Extra Data Size": s.get("extradata_size"),
                        }
                    ),
                )

            if len(s.get("disposition", {})) > 0:
                _disposition: dict[str, int | str] = s.get("disposition")
                _ = ResultSection(
                    title_text="Stream Disposition",
                    parent=sub_res,
                    body_format=BODY_FORMAT.KEY_VALUE,
                    body=json.dumps(
                        {
                            "Default": _disposition.get("default"),
                            "Dub": _disposition.get("dub"),
                            "Original": _disposition.get("original"),
                            "Comment": _disposition.get("comment"),
                            "Lyrics": _disposition.get("lyrics"),
                            "Karaoke": _disposition.get("karaoke"),
                            "Forced": _disposition.get("forced"),
                            "Hearing Impaired": _disposition.get("hearing_impaired"),
                            "Visual Impaired": _disposition.get("visual_impaired"),
                            "Clean Effects": _disposition.get("clean_effects"),
                            "Attached Pic": _disposition.get("attached_pic"),
                            "Timed Thumbnails": _disposition.get("timed_thumbnails"),
                            "Captions": _disposition.get("captions"),
                            "Descriptions": _disposition.get("descriptions"),
                            "Metadata": _disposition.get("metadata"),
                            "Dependent": _disposition.get("dependent"),
                            "Still Image": _disposition.get("still_image"),
                        }
                    ),
                )

            if len(s.get("tags", {})) > 0:
                _tags: dict[str, str | int] = s.get("tags")
                _ = ResultSection(
                    title_text="Stream tags",
                    parent=sub_res,
                    body_format=BODY_FORMAT.KEY_VALUE,
                    body=json.dumps(
                        {
                            "Language": _tags.get("language"),
                            "Handler Name": _tags.get("handler_name"),
                            "Vendor ID": _tags.get("vendor_id"),
                            "Encoder": _tags.get("encoder"),
                            "Creation Time": _tags.get("creation_time"),
                        }
                    ),
                )
