"""Submit one job to an explicitly selected local ComfyUI server."""

import json
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from cli_support import InputError, parse_json

MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024


class ComfyError(InputError):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.details = details


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ComfyClient:
    def __init__(self, server, timeout):
        url = urlsplit(server)
        if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "::1", "localhost")
                or url.username is not None or url.path not in ("", "/") or url.query or url.fragment):
            raise InputError("Use a local ComfyUI HTTP address with no path or credentials")
        host = "[::1]" if url.hostname == "::1" else "127.0.0.1"
        port = f":{url.port}" if url.port is not None else ""
        self.server = f"http://{host}{port}"
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirects())

    def request(self, route, *, data=None, content_type=None, limit=MAX_JSON_BYTES, timeout=10):
        headers = {"Content-Type": content_type} if content_type else {}
        request = Request(self.server + route, data=data, headers=headers)
        with self.opener.open(request, timeout=timeout) as response:
            result = response.read(limit + 1)
        if len(result) > limit:
            raise ComfyError("RESPONSE_TOO_LARGE", f"ComfyUI response exceeds the limit for {route}")
        return result

    def json(self, route, **options):
        raw = self.request(route, **options)
        result = parse_json(raw.decode("utf-8"))
        if not isinstance(result, dict):
            raise ComfyError("INVALID_RESPONSE", f"Expected an object from {route}")
        return result

    def upload(self, image, suffix):
        boundary = uuid.uuid4().hex
        name = f"visual-accuracy-{uuid.uuid4().hex}{suffix}"
        prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                  'Content-Type: application/octet-stream\r\n\r\n')
        data = prefix.encode("ascii") + image + f"\r\n--{boundary}--\r\n".encode("ascii")
        result = self.json("/upload/image", data=data, content_type=f"multipart/form-data; boundary={boundary}")
        returned_name = result.get("name")
        folder = result.get("subfolder", "")
        if (not isinstance(returned_name, str) or not returned_name or not isinstance(folder, str)
                or result.get("type", "input") != "input"):
            raise ComfyError("INVALID_UPLOAD", "ComfyUI did not return an input image name")
        return f"{folder}/{returned_name}" if folder else returned_name

    def submit(self, graph, timeout):
        body = json.dumps({"prompt": graph}, ensure_ascii=False).encode("utf-8")
        try:
            result = self.json("/prompt", data=body, content_type="application/json", timeout=timeout)
        except HTTPError as error:
            if error.code not in (400, 422):
                raise ComfyError("SUBMISSION_UNKNOWN", f"ComfyUI returned HTTP {error.code} for the job") from error
            with error:
                raw = error.read(MAX_JSON_BYTES).decode("utf-8", errors="replace")
            raise ComfyError("WORKFLOW_REJECTED", "ComfyUI rejected the workflow", raw) from error
        except (OSError, InputError, UnicodeError) as error:
            raise ComfyError("SUBMISSION_UNKNOWN", "No reliable confirmation from ComfyUI; the job may exist") from error
        if result.get("error"):
            raise ComfyError("WORKFLOW_REJECTED", "ComfyUI rejected the workflow", result)
        prompt_id = result.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            raise ComfyError("SUBMISSION_UNKNOWN", "ComfyUI did not return a job identifier")
        return prompt_id

    def start(self, graph):
        deadline = time.monotonic() + self.timeout
        return self.submit(graph, min(10, self.timeout)), deadline

    def result(self, prompt_id, output_node, deadline):
        route = "/history/" + quote(prompt_id, safe="")
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                history = self.json(route, timeout=min(10, remaining))
            except TimeoutError as error:
                raise ComfyError("TIMEOUT", "Timed out waiting for ComfyUI history") from error
            item = history.get(prompt_id)
            if item is not None:
                status = item.get("status", {}) if isinstance(item, dict) else None
                if not isinstance(status, dict):
                    raise ComfyError("INVALID_RESPONSE", "Invalid ComfyUI history entry")
                if status.get("status_str") in ("error", "interrupted"):
                    raise ComfyError("EXECUTION_ERROR", "ComfyUI failed to execute the job", status.get("messages"))
                if status.get("completed") is True:
                    return select_image(item, output_node)
            time.sleep(min(0.5, max(0, deadline - time.monotonic())))
        raise ComfyError("TIMEOUT", "The ComfyUI job did not finish before the deadline")

    def download(self, image):
        return self.request("/view?" + urlencode(image), limit=MAX_IMAGE_BYTES)


def select_image(entry, output_node):
    outputs = entry.get("outputs")
    output = outputs.get(output_node) if isinstance(outputs, dict) else None
    images = output.get("images") if isinstance(output, dict) else None
    if not isinstance(images, list) or len(images) != 1 or not isinstance(images[0], dict):
        raise ComfyError("OUTPUT_COUNT", "The selected workflow output must contain exactly one image")
    image = images[0]
    filename, subfolder, kind = image.get("filename"), image.get("subfolder", ""), image.get("type")
    if not isinstance(filename, str) or not filename or not isinstance(subfolder, str) or kind not in ("temp", "output"):
        raise ComfyError("INVALID_OUTPUT", "ComfyUI did not return a valid output image descriptor")
    return {"filename": filename, "subfolder": subfolder, "type": kind}
