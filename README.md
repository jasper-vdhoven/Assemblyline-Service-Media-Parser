# Assemblyline Service Media Parser

Service for the CCCS Assemblyline platform to analyse various media files via FFMPEG.

## Service Overview

This service uses the probe functionality inside FFMPEG to parse various media files and codecs, such as:

- MP4
- MOV
- H264
- H265
- AV1
- Gif
- Webp
- AAC

Details such as encoder settings, added tags and metadata are added to the service output. In addition, 10 thumbnails
are created from the file if applicable.

# Future Ideas

- Heuristics
    - Weird or unusual metadata
    - Platform detection (YT, Instagram, etc.)

