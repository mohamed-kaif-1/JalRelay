export function newRequestId() {
  if (globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return `req-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export class ApiError extends Error {
  constructor(status, code, message, fieldErrors = {}, retryable = false) {
    super(message);
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
    this.retryable = retryable;
  }
}

async function parseResponse(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const err = body?.error || {};
    throw new ApiError(
      response.status,
      err.code || "HTTP_ERROR",
      err.message || `Request failed (${response.status}).`,
      err.field_errors || {},
      Boolean(err.retryable)
    );
  }
  return {
    data: body?.data,
    requestId: body?.request_id || "",
    isMock: response.headers.get("X-JalRelay-Mock") === "true",
  };
}

export function createApiClient(getCsrfToken) {
  async function requestJson(method, path, payload = null, signal = undefined) {
    const headers = {};
    if (payload !== null) {
      headers["Content-Type"] = "application/json";
    }
    const csrf = getCsrfToken();
    if (csrf && method !== "GET") {
      headers["X-CSRF-Token"] = csrf;
    }
    let response;
    try {
      response = await fetch(path, {
        method,
        credentials: "same-origin",
        headers,
        body: payload !== null ? JSON.stringify(payload) : undefined,
        signal,
      });
    } catch (err) {
      if (err?.name === "AbortError") throw err;
      throw new ApiError(0, "NETWORK_ERROR", "Network request did not complete.", {}, true);
    }
    return parseResponse(response);
  }

  async function requestMultipart(path, formData, signal = undefined) {
    const headers = {};
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    let response;
    try {
      response = await fetch(path, {
        method: "POST",
        credentials: "same-origin",
        headers,
        body: formData,
        signal,
      });
    } catch (err) {
      if (err?.name === "AbortError") throw err;
      throw new ApiError(0, "NETWORK_ERROR", "Network request did not complete.", {}, true);
    }
    return parseResponse(response);
  }

  return {
    bootstrapSession: (requestId) =>
      requestJson("POST", "/api/v1/sessions", { request_id: requestId }),
    switchActor: (actorId, requestId) =>
      requestJson("POST", "/api/v1/sessions/actor", { actor_id: actorId, request_id: requestId }),
    listSources: () => requestJson("GET", "/api/v1/sources"),
    listReports: () => requestJson("GET", "/api/v1/reports"),
    createReport: (language, requestId) =>
      requestJson("POST", "/api/v1/reports", { language, request_id: requestId }),
    getReport: (reportId) => requestJson("GET", `/api/v1/reports/${encodeURIComponent(reportId)}`),
    patchReport: (reportId, expectedVersion, fields, requestId, signal) =>
      requestJson(
        "PATCH",
        `/api/v1/reports/${encodeURIComponent(reportId)}`,
        { expected_version: expectedVersion, fields, request_id: requestId },
        signal
      ),
    sendVoiceTurn: (reportId, formData, signal) =>
      requestMultipart(`/api/v1/reports/${encodeURIComponent(reportId)}/turns`, formData, signal),
    createConfirmation: (reportId, expectedVersion, language, requestId, signal) =>
      requestJson(
        "POST",
        `/api/v1/reports/${encodeURIComponent(reportId)}/confirmation`,
        { expected_version: expectedVersion, language, request_id: requestId },
        signal
      ),
    submitButton: (reportId, token, expectedVersion, requestId, signal) =>
      requestJson(
        "POST",
        `/api/v1/reports/${encodeURIComponent(reportId)}/submit`,
        {
          token,
          expected_version: expectedVersion,
          request_id: requestId,
          confirmation_method: "button",
        },
        signal
      ),
    submitVoice: (reportId, formData, signal) =>
      requestMultipart(`/api/v1/reports/${encodeURIComponent(reportId)}/submit`, formData, signal),
    reviewReport: (reportId, action, reason, expectedVersion, requestId) =>
      requestJson("POST", `/api/v1/reports/${encodeURIComponent(reportId)}/review`, {
        action,
        reason,
        expected_version: expectedVersion,
        request_id: requestId,
      }),
    lookupTyped: (query) => requestJson("POST", "/api/v1/lookup", query),
    lookupVoice: (formData, signal) => requestMultipart("/api/v1/lookup/turns", formData, signal),
  };
}
