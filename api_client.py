"""Safe, small OpenAI-compatible chat-completions client for the public app."""

from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urlsplit


class ApiRequestError(ValueError):
    """A user-safe API configuration or request error."""


def normalize_endpoint(base_url: str) -> tuple[str, str]:
    raw_url = (base_url or "").strip()
    try:
        parsed = urlsplit(raw_url)
        port = parsed.port or 443
    except ValueError as exc:
        raise ApiRequestError("API 地址格式不正确。") from exc

    if parsed.scheme.lower() != "https":
        raise ApiRequestError("API 地址必须使用 HTTPS。")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ApiRequestError("请填写有效的 API 基础地址，不要在地址中放账号或密钥。")
    if parsed.query or parsed.fragment:
        raise ApiRequestError("API 地址不要包含查询参数或片段。")
    if port != 443:
        raise ApiRequestError("出于安全考虑，只允许 HTTPS 默认端口 443。")

    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost")):
        raise ApiRequestError("API 地址必须指向公网服务。")

    path = parsed.path.rstrip("/")
    if path.endswith("/chat/completions"):
        endpoint_path = path
    else:
        endpoint_path = f"{path}/chat/completions" if path else "/chat/completions"
    return host, endpoint_path


def _resolve_public_ip(host: str) -> str:
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ApiRequestError("无法解析 API 地址，请检查地址是否正确。") from exc

    addresses: list[str] = []
    for record in records:
        raw_address = record[4][0].split("%", 1)[0]
        try:
            address = ipaddress.ip_address(raw_address)
        except ValueError as exc:
            raise ApiRequestError("API 地址解析失败。") from exc
        if not address.is_global:
            raise ApiRequestError("API 地址必须解析到公网 IP，不能指向本机或内网。")
        if raw_address not in addresses:
            addresses.append(raw_address)

    if not addresses:
        raise ApiRequestError("没有找到可用的公网 API 地址。")
    return addresses[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the already-validated IP while retaining TLS host checks."""

    def __init__(self, host: str, pinned_ip: str, timeout: float = 30) -> None:
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        raw_socket = socket.create_connection((self._pinned_ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)


def chat_completion(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int = 800,
) -> str:
    """Call a public HTTPS OpenAI-compatible Chat Completions endpoint."""
    if not api_key.strip():
        raise ApiRequestError("请先填写 API 密钥。")
    if not model.strip():
        raise ApiRequestError("请先填写模型名称。")

    host, endpoint_path = normalize_endpoint(base_url)
    pinned_ip = _resolve_public_ip(host)
    payload = json.dumps(
        {"model": model.strip(), "messages": messages, "max_tokens": max_tokens},
        ensure_ascii=False,
    ).encode("utf-8")
    connection = _PinnedHTTPSConnection(host, pinned_ip, timeout=30)
    try:
        connection.request(
            "POST",
            endpoint_path,
            body=payload,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json",
                "User-Agent": "BasketballRulesStudy/1.0",
            },
        )
        response = connection.getresponse()
        body = response.read(1_000_000)
        if response.status < 200 or response.status >= 300:
            if response.status in (301, 302, 303, 307, 308):
                raise ApiRequestError("API 服务返回了跳转地址。请填写最终的 HTTPS API 地址。")
            messages_by_status = {
                401: "API 密钥无效或已过期，请检查后重试。",
                403: "该密钥没有调用此模型的权限。",
                404: "API 地址或模型名称不存在，请核对服务商提供的信息。",
                429: "API 额度不足或请求过多，请检查服务商账户。",
            }
            message = messages_by_status.get(response.status, f"API 服务返回错误（HTTP {response.status}）。")
            raise ApiRequestError(message)
    except (socket.timeout, TimeoutError) as exc:
        raise ApiRequestError("API 请求超时，请稍后重试。") from exc
    except ssl.SSLError as exc:
        raise ApiRequestError("无法验证 API 服务的 HTTPS 证书。") from exc
    except http.client.HTTPException as exc:
        raise ApiRequestError("API 服务连接中断，请检查接口地址后重试。") from exc
    except OSError as exc:
        raise ApiRequestError("无法连接 API 服务，请检查地址或稍后重试。") from exc
    finally:
        connection.close()

    try:
        data = json.loads(body.decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise ApiRequestError("API 已响应，但返回格式不符合 Chat Completions 规范。") from exc

    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        text_parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        answer = "\n".join(part for part in text_parts if part).strip()
        if answer:
            return answer
    raise ApiRequestError("API 返回了空内容，请检查模型或服务商设置。")

