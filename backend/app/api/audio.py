"""Bounded multipart decoding and verified PCM WAV bytes."""

import hashlib
import struct
import wave
from collections.abc import AsyncIterator
from dataclasses import dataclass
from io import BytesIO
from typing import TypeVar

from fastapi import Request
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.errors import ApiError, body_validation
from app.contract_requests import AUDIO_UPLOAD_MIME, SessionRequest
from app.contracts import AudioInput, ErrorCode
from app.settings import Settings

Payload = TypeVar("Payload", bound=SessionRequest)
MULTIPART_OVERHEAD_BYTES = 16 * 1024


@dataclass(frozen=True)
class Recording:
    audio: AudioInput
    payload_hash: str


class AudioBodyTooLarge(MultiPartException):
    pass


def too_large() -> ApiError:
    return ApiError(ErrorCode.AUDIO_TOO_LARGE, "The recording exceeds the byte or duration limit.")


def invalid_audio() -> ApiError:
    return ApiError(
        ErrorCode.VALIDATION_ERROR,
        "Upload a valid PCM WAV recording.",
        field_errors={"audio": ["Use audio/wav with uncompressed PCM."]},
    )


def request_media_type(request: Request) -> str:
    return request.headers.get("content-type", "").split(";", 1)[0].strip().lower()


async def read_recording(  # noqa: UP047
    request: Request, model: type[Payload]
) -> tuple[Payload, Recording]:
    settings = request.app.state.settings
    if request_media_type(request) != "multipart/form-data":
        raise invalid_audio()

    async def bounded() -> AsyncIterator[bytes]:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > settings.max_audio_bytes + MULTIPART_OVERHEAD_BYTES:
                raise AudioBodyTooLarge("Audio multipart body exceeds the limit.")
            yield chunk

    parser = MultiPartParser(
        request.headers,
        bounded(),
        max_files=1,
        max_fields=6,
        max_part_size=4096,
    )
    try:
        form = await parser.parse()
    except AudioBodyTooLarge as error:
        raise too_large() from error
    except (MultiPartException, ValueError) as error:
        raise invalid_audio() from error
    try:
        fields = dict(form)
        request.state.request_id = fields.get("request_id")
        if len(fields) != len(form.multi_items()):
            raise ApiError(ErrorCode.VALIDATION_ERROR, "Multipart field names must be unique.")
        try:
            body = model.model_validate(fields)
        except ValidationError as error:
            raise body_validation(error) from error
        upload = fields["audio"]
        if not isinstance(upload, UploadFile) or upload.content_type != AUDIO_UPLOAD_MIME:
            raise invalid_audio()
        original = await upload.read(settings.max_audio_bytes + 1)
        if len(original) > settings.max_audio_bytes:
            raise too_large()
        recording = canonical_wav(original, settings)
        return body, Recording(
            audio=AudioInput(content=recording, mime=AUDIO_UPLOAD_MIME, filename="recording.wav"),
            payload_hash=hashlib.sha256(original).hexdigest(),
        )
    finally:
        await form.close()


def canonical_wav(original: bytes, settings: Settings) -> bytes:
    try:
        with wave.open(BytesIO(original), "rb") as source:
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            rate = source.getframerate()
            frame_count = source.getnframes()
            if frame_count > settings.max_audio_seconds * rate:
                raise too_large()
            if frame_count == 0 or sample_width not in {1, 2, 3, 4}:
                raise invalid_audio()
            frames = source.readframes(frame_count)
            if len(frames) != frame_count * channels * sample_width:
                raise invalid_audio()
        output = BytesIO()
        with wave.open(output, "wb") as target:
            target.setparams((channels, sample_width, rate, frame_count, "NONE", "not compressed"))
            target.writeframes(frames)
        return output.getvalue()
    except (wave.Error, EOFError, OverflowError, struct.error) as error:
        raise invalid_audio() from error
