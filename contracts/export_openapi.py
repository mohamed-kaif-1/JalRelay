"""Export the agreed API surface before all handlers are implemented.

Run from the project root with ``python -m contracts.export_openapi``.
"""

import json
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path

from pydantic import BaseModel, TypeAdapter
from pydantic.json_schema import JsonSchemaMode, models_json_schema

from app.contract_requests import (
    AUDIO_UPLOAD_MIME,
    ButtonSubmitRequest,
    ConfirmationRequest,
    CreateReportRequest,
    LookupRequest,
    LookupTurnRequest,
    PatchReportRequest,
    ReportTurnRequest,
    ReviewRequest,
    SessionRequest,
    SwitchActorRequest,
    VoiceSubmitRequest,
)
from app.contracts import (
    CONTRACT_VERSION,
    Confirmation,
    ErrorEnvelope,
    Health,
    LookupResult,
    LookupTurnResult,
    Receipt,
    Report,
    ReportDetail,
    ReportState,
    SessionResult,
    Source,
    SuccessEnvelope,
    TurnResult,
    UUIDString,
)

JSON = "application/json"
MULTIPART = "multipart/form-data"
SESSION_COOKIE = "jalrelay_session"
CSRF_HEADER = "X-CSRF-Token"
MUTATION_ERRORS = (403, 404, 409, 422)
AUDIO_ERRORS = (403, 404, 409, 413, 422, 429, 503, 504)


@dataclass(frozen=True)
class Operation:
    name: str
    method: str
    path: str
    output: type[BaseModel]
    inputs: dict[str, type[BaseModel]] = field(default_factory=dict)
    errors: tuple[int, ...] = ()


OPERATIONS = (
    Operation("health", "get", "/healthz", Health),
    Operation(
        "createSession",
        "post",
        "/sessions",
        SuccessEnvelope[SessionResult],
        {JSON: SessionRequest},
        (403, 409, 422),
    ),
    Operation(
        "switchActor",
        "post",
        "/sessions/actor",
        SuccessEnvelope[SessionResult],
        {JSON: SwitchActorRequest},
        MUTATION_ERRORS,
    ),
    Operation("listSources", "get", "/sources", SuccessEnvelope[list[Source]], errors=(403, 404)),
    Operation(
        "createReport",
        "post",
        "/reports",
        SuccessEnvelope[Report],
        {JSON: CreateReportRequest},
        MUTATION_ERRORS,
    ),
    Operation(
        "listReports",
        "get",
        "/reports",
        SuccessEnvelope[list[Report]],
        errors=(403, 404, 422),
    ),
    Operation(
        "reportDetail",
        "get",
        "/reports/{id}",
        SuccessEnvelope[ReportDetail],
        errors=(403, 404, 422),
    ),
    Operation(
        "patchReport",
        "patch",
        "/reports/{id}",
        SuccessEnvelope[Report],
        {JSON: PatchReportRequest},
        MUTATION_ERRORS,
    ),
    Operation(
        "reportTurn",
        "post",
        "/reports/{id}/turns",
        SuccessEnvelope[TurnResult],
        {MULTIPART: ReportTurnRequest},
        AUDIO_ERRORS,
    ),
    Operation(
        "confirmReport",
        "post",
        "/reports/{id}/confirmation",
        SuccessEnvelope[Confirmation],
        {JSON: ConfirmationRequest},
        MUTATION_ERRORS,
    ),
    Operation(
        "submitReport",
        "post",
        "/reports/{id}/submit",
        SuccessEnvelope[Receipt],
        {JSON: ButtonSubmitRequest, MULTIPART: VoiceSubmitRequest},
        AUDIO_ERRORS,
    ),
    Operation(
        "reviewReport",
        "post",
        "/reports/{id}/review",
        SuccessEnvelope[Report],
        {JSON: ReviewRequest},
        MUTATION_ERRORS,
    ),
    Operation(
        "lookup",
        "post",
        "/lookup",
        SuccessEnvelope[LookupResult],
        {JSON: LookupRequest},
        MUTATION_ERRORS,
    ),
    Operation(
        "lookupTurn",
        "post",
        "/lookup/turns",
        SuccessEnvelope[LookupTurnResult],
        {MULTIPART: LookupTurnRequest},
        AUDIO_ERRORS,
    ),
)


def build_openapi() -> dict:
    models: list[tuple[type[BaseModel], JsonSchemaMode]] = [(ErrorEnvelope, "serialization")]
    for operation in OPERATIONS:
        models.append((operation.output, "serialization"))
        models.extend((model, "validation") for model in operation.inputs.values())
    refs, definitions = models_json_schema(models, ref_template="#/components/schemas/{model}")
    paths: dict[str, dict] = {}
    for operation in OPERATIONS:
        path = operation.path if operation.path == "/healthz" else f"/api/v1{operation.path}"
        responses = {"200": _response(200, refs[operation.output, "serialization"])}
        responses.update(
            {
                str(code): _response(code, refs[ErrorEnvelope, "serialization"])
                for code in operation.errors
            }
        )
        item = {"operationId": operation.name, "responses": responses}
        if operation.inputs:
            item["requestBody"] = {
                "required": True,
                "content": {
                    media_type: {"schema": refs[model, "validation"]}
                    for media_type, model in operation.inputs.items()
                },
            }
            if MULTIPART in operation.inputs:
                item["requestBody"]["content"][MULTIPART]["encoding"] = {
                    "audio": {"contentType": AUDIO_UPLOAD_MIME}
                }

        if operation.name not in {"health", "createSession"}:
            item["security"] = [{"sessionCookie": []}]
        if operation.name in {"createSession", "switchActor"}:
            responses["200"]["headers"] = {
                "Set-Cookie": {
                    "description": "HttpOnly demo session cookie",
                    "schema": {"type": "string"},
                }
            }
        parameters = _parameters(operation)
        if parameters:
            item["parameters"] = parameters
        paths.setdefault(path, {})[operation.method] = item

    return {
        "openapi": "3.1.0",
        "info": {"title": "JalRelay API", "version": CONTRACT_VERSION},
        "paths": paths,
        "components": {
            "schemas": definitions["$defs"],
            "securitySchemes": {
                "sessionCookie": {"type": "apiKey", "in": "cookie", "name": SESSION_COOKIE}
            },
        },
    }


def _response(status: int, schema: dict) -> dict:
    # Python 3.13 updated these phrases. Keep generated OpenAPI stable across hosts.
    phrases = {413: "Content Too Large", 422: "Unprocessable Content"}
    description = phrases.get(status, HTTPStatus(status).phrase)
    return {"description": description, "content": {JSON: {"schema": schema}}}


def _parameters(operation: Operation) -> list[dict]:
    parameters = []
    if "{id}" in operation.path:
        parameters.append(
            {
                "name": "id",
                "in": "path",
                "required": True,
                "schema": TypeAdapter(UUIDString).json_schema(),
            }
        )
    if operation.name == "listReports":
        parameters.append(
            {
                "name": "state",
                "in": "query",
                "required": False,
                "schema": TypeAdapter(ReportState).json_schema(),
            }
        )
    if operation.inputs and operation.name != "createSession":
        parameters.append(
            {
                "name": CSRF_HEADER,
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        )
    return parameters


if __name__ == "__main__":
    Path(__file__).with_name("openapi.json").write_text(
        json.dumps(build_openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
