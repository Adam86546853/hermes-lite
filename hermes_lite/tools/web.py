from __future__ import annotations

from html.parser import HTMLParser
import json
import os
from ipaddress import ip_address
from urllib.parse import parse_qs, urlparse

import httpx

from .registry import Tool, ToolRegistry


class DuckDuckGoHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict] = []
        self._capture_title = False
        self._capture_snippet = False
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []
        self._href = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        classes = set(attr.get("class", "").split())
        if tag == "a" and "result__a" in classes:
            self._capture_title = True
            self._title_parts = []
            self._href = attr.get("href", "")
        elif "result__snippet" in classes:
            self._capture_snippet = True
            self._snippet_parts = []

    def handle_data(self, data: str) -> None:
        if self._capture_title:
            self._title_parts.append(data)
        if self._capture_snippet:
            self._snippet_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._capture_title:
            title = " ".join("".join(self._title_parts).split())
            url = _decode_duckduckgo_url(self._href)
            if title and url:
                self.results.append({"title": title, "url": url, "snippet": ""})
            self._capture_title = False
        elif self._capture_snippet:
            snippet = " ".join("".join(self._snippet_parts).split())
            if snippet and self.results and not self.results[-1].get("snippet"):
                self.results[-1]["snippet"] = snippet
            self._capture_snippet = False


def _decode_duckduckgo_url(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    query = parse_qs(parsed.query)
    if "uddg" in query and query["uddg"]:
        return query["uddg"][0]
    return href


def _is_private_host(host: str) -> bool:
    if host in {"localhost"} or host.endswith(".localhost"):
        return True
    try:
        addr = ip_address(host)
    except ValueError:
        return False
    return addr.is_private or addr.is_loopback or addr.is_link_local


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http/https URLs are allowed")
    if parsed.hostname and _is_private_host(parsed.hostname):
        raise ValueError("Refusing private, loopback, or link-local URL")


def register_web_tools(
    registry: ToolRegistry,
    tavily_api_key_env: str = "TAVILY_API_KEY",
    max_results: int = 5,
    brave_api_key_env: str = "BRAVE_SEARCH_API_KEY",
) -> None:
    def web_fetch(args: dict) -> str:
        url = str(args["url"])
        _check_url(url)
        with httpx.Client(follow_redirects=True, timeout=20) as client:
            response = client.get(url)
            final_url = str(response.url)
            _check_url(final_url)
            text = response.text[:20000]
        return json.dumps({"success": True, "url": final_url, "status_code": response.status_code, "content": text}, ensure_ascii=False)

    def web_search(args: dict) -> str:
        brave_api_key = os.getenv(brave_api_key_env, "")
        if brave_api_key:
            return brave_search(args, brave_api_key)
        api_key = os.getenv(tavily_api_key_env, "")
        if not api_key:
            return duckduckgo_search(args)
        payload = {"api_key": api_key, "query": args["query"], "max_results": int(args.get("max_results", max_results)), "include_answer": True}
        response = httpx.post("https://api.tavily.com/search", json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()
        results = [
            {"title": item.get("title"), "url": item.get("url"), "snippet": item.get("content")}
            for item in data.get("results", [])
        ]
        return json.dumps({"success": True, "provider": "tavily", "answer": data.get("answer"), "results": results}, ensure_ascii=False)

    def brave_search(args: dict, api_key: str) -> str:
        response = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": args["query"], "count": int(args.get("max_results", max_results))},
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": api_key,
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        results = [
            {"title": item.get("title"), "url": item.get("url"), "snippet": item.get("description")}
            for item in data.get("web", {}).get("results", [])
        ]
        return json.dumps({"success": True, "provider": "brave", "answer": None, "results": results}, ensure_ascii=False)

    def duckduckgo_search(args: dict) -> str:
        response = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": args["query"]},
            headers={"User-Agent": "HermesLite/0.1 (+https://duckduckgo.com/html/)"},
            follow_redirects=True,
            timeout=30,
        )
        response.raise_for_status()
        parser = DuckDuckGoHTMLParser()
        parser.feed(response.text)
        results = parser.results[: int(args.get("max_results", max_results))]
        if not results:
            return json.dumps({"success": False, "provider": "duckduckgo_html", "error": "No search results found"}, ensure_ascii=False)
        return json.dumps({"success": True, "provider": "duckduckgo_html", "answer": None, "results": results}, ensure_ascii=False)

    def weather_lookup(args: dict) -> str:
        location = str(args.get("location", "")).strip()
        if not location:
            return json.dumps({"success": False, "error": "location is required"}, ensure_ascii=False)

        geocode = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": location, "count": 1, "language": "zh", "format": "json"},
            timeout=20,
        )
        geocode.raise_for_status()
        geocode_data = geocode.json()
        results = geocode_data.get("results") or []
        if not results:
            return json.dumps({"success": False, "error": f"Location not found: {location}"}, ensure_ascii=False)

        place = results[0]
        forecast = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
                "timezone": "auto",
            },
            timeout=20,
        )
        forecast.raise_for_status()
        forecast_data = forecast.json()
        return json.dumps(
            {
                "success": True,
                "location": {
                    "name": place.get("name"),
                    "country": place.get("country"),
                    "admin1": place.get("admin1"),
                    "latitude": place.get("latitude"),
                    "longitude": place.get("longitude"),
                },
                "timezone": forecast_data.get("timezone"),
                "current": forecast_data.get("current", {}),
                "units": forecast_data.get("current_units", {}),
                "source": "Open-Meteo",
            },
            ensure_ascii=False,
        )

    registry.register(Tool("web_fetch", "Fetch an external web page after URL safety checks.", {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}, web_fetch))
    registry.register(Tool("web_search", "Search the web for current information. Provider priority: Brave Search API when BRAVE_SEARCH_API_KEY is configured, Tavily when TAVILY_API_KEY is configured, otherwise DuckDuckGo HTML fallback.", {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}, web_search))
    registry.register(Tool("weather_lookup", "Look up current weather for a city or location using Open-Meteo without an API key. If the user does not provide a location, ask for one or explain that location is required.", {"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"]}, weather_lookup))
