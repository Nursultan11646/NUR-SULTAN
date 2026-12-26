"""Create a configured ADMINS-PRO client script from a repository template."""

from __future__ import annotations

import argparse
import ipaddress
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit

TEMPLATES = {
    "pc": Path(__file__).resolve().parents[1] / "clients" / "pc_agent.py",
    "mobile": Path(__file__).resolve().parents[1] / "clients" / "mobile_agent.py",
}
PLACEHOLDER_SERVER = '"__SERVER_URL__"'
PLACEHOLDER_TOKEN = '"__CLIENT_TOKEN__"'


def _server_url(server: str, port: int) -> str:
    candidate = server.strip()
    if not candidate:
        raise ValueError("Сервердің IP-мекенжайын не LAN хостын енгізіңіз.")
    if "://" not in candidate:
        try:
            address = ipaddress.ip_address(candidate.strip("[]"))
            host = f"[{address}]" if address.version == 6 else str(address)
            candidate = f"http://{host}"
        except ValueError:
            candidate = f"http://{candidate}"
    try:
        parsed = urlsplit(candidate)
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValueError("Сервер мекенжайы не порт пішімі жарамсыз.") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Сервер мекенжайы жарамсыз; http(s)://host түрін қолданыңыз.")
    if parsed.username or parsed.password or parsed_port is not None or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("Тек сервердің IP-мекенжайы/аты мен портын енгізіңіз.")
    host = parsed.hostname
    if ":" in host:
        host = f"[{host}]"
    scheme = parsed.scheme
    return f"{scheme}://{host}:{port}"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="ADMINS-PRO клиент агентін баптау.")
    parser.add_argument("--server", required=True, help="Сервердің LAN IP-мекенжайы немесе хосты")
    parser.add_argument("--port", type=int, default=8765, help="Сервер порты (әдепкі: 8765)")
    parser.add_argument("--platform", choices=sorted(TEMPLATES), default="pc")
    parser.add_argument("--token", help="CLIENT_TOKEN; берілмесе, қауіпсіз токен жасалады")
    parser.add_argument("--output", required=True, help="Жасалатын Python файлының жолы")
    args = parser.parse_args()

    if not 1 <= args.port <= 65535:
        parser.error("--port мәні 1 мен 65535 аралығында болуы керек.")

    token = args.token or secrets.token_urlsafe(32)
    if len(token) < 32 or "\n" in token or "\r" in token:
        parser.error("Клиент токені кемінде 32 таңбалы бір жол болуы керек.")
    try:
        server_url = _server_url(args.server, args.port)
    except ValueError as exc:
        parser.error(str(exc))

    template_path = TEMPLATES[args.platform]
    source = template_path.read_text(encoding="utf-8")
    if PLACEHOLDER_SERVER not in source or PLACEHOLDER_TOKEN not in source:
        print(f"Қате: үлгі файлында баптау маркерлері жоқ: {template_path}", file=sys.stderr)
        return 1

    configured = source.replace(PLACEHOLDER_SERVER, repr(server_url), 1)
    configured = configured.replace(PLACEHOLDER_TOKEN, repr(token), 1)
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(configured, encoding="utf-8")
    print(f"Клиент файлы жасалды: {output}")
    print(f"Сервер CLIENT_TOKEN ретінде мына токенді қолдануы керек:\n{token}")
    print("Бұл токенді құпия сақтап, тек рұқсат берілген құрылғыларға таратыңыз.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
