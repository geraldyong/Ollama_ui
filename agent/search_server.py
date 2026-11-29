"""Local, read-only search tool for Ollama Lab."""

import json
import os
import re
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen

MAX_RESULTS = 5


def read_search(url, **headers):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", **headers})
    with urlopen(request, timeout=10) as response:
        return response.read(1_000_000).decode("utf-8", errors="replace")


def result_url(link):
    parsed = urlsplit(link)
    if parsed.hostname in {"duckduckgo.com", "lite.duckduckgo.com"} and parsed.path == "/l/":
        link = parse_qs(parsed.query).get("uddg", [""])[0]
        parsed = urlsplit(link)
    if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username:
        return link
    return ""


class SearchResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.capture = None
        self.text = []
        self.blocked = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if "anomaly-modal" in " ".join(classes) or attrs.get("id") == "challenge-form":
            self.blocked = True
        if tag == "a" and "result-link" in classes:
            url = result_url(attrs.get("href", ""))
            if url:
                self.results.append({"url": url, "title": "", "snippet": ""})
                self.capture = ("a", "title")
                self.text = []
        elif tag == "td" and "result-snippet" in classes and self.results:
            self.capture = ("td", "snippet")
            self.text = []

    def handle_data(self, data):
        if self.capture:
            self.text.append(data)

    def handle_endtag(self, tag):
        if self.capture and tag == self.capture[0]:
            self.results[-1][self.capture[1]] = " ".join("".join(self.text).split())[:500]
            self.capture = None


def search(query):
    key = os.getenv("BRAVE_SEARCH_API_KEY")
    if key:
        params = urlencode({"q": query, "count": MAX_RESULTS, "safesearch": "moderate"})
        data = json.loads(read_search(
            f"https://api.search.brave.com/res/v1/web/search?{params}",
            Accept="application/json",
            **{"X-Subscription-Token": key},
        ))
        results = [
            {"url": result_url(item["url"]), "title": item["title"][:200],
             "snippet": item.get("description", "")[:500]}
            for item in data.get("web", {}).get("results", [])
        ]
        return "Brave Search", [item for item in results if item["url"]][:MAX_RESULTS]

    params = urlencode({"q": query, "kp": "-1"})
    parser = SearchResults()
    try:
        parser.feed(read_search(f"https://lite.duckduckgo.com/lite/?{params}"))
    except OSError:
        parser.blocked = True
    results = [item for item in parser.results if item["title"]][:MAX_RESULTS]
    if results or not parser.blocked:
        return "DuckDuckGo", results

    # Keep a documented, keyless lookup available when DuckDuckGo blocks automation.
    params = urlencode({"q": query, "limit": MAX_RESULTS})
    data = json.loads(read_search(
        f"https://en.wikipedia.org/w/rest.php/v1/search/page?{params}",
        **{"User-Agent": "OllamaLab/1.0 (local interactive web-search tool)"},
    ))
    return "Wikipedia fallback", [
        {"url": "https://en.wikipedia.org/wiki/" + quote(page["key"], safe=""),
         "title": page["title"][:200],
         "snippet": unescape(re.sub(r"<[^>]+>", "", page.get("excerpt") or ""))[:500]}
        for page in data.get("pages", [])
    ]


WEATHER_CODES = {
    0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 56: "Light freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Light freezing rain",
    67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Light rain showers", 81: "Rain showers",
    82: "Heavy rain showers", 85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail",
}


def current_weather(location):
    name, _, region = location.partition(",")
    params = urlencode({"name": name.strip(), "count": 10, "language": "en"})
    data = json.loads(read_search(f"https://geocoding-api.open-meteo.com/v1/search?{params}"))
    places = data.get("results", [])
    if region:
        wanted = region.strip().casefold()
        places = [
            place for place in places
            if wanted in {place.get(key, "").casefold() for key in ("country", "country_code", "admin1")}
        ]
    if not places:
        return None

    place = places[0]
    params = urlencode({
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
        "timezone": "auto",
        "forecast_days": 1,
    })
    data = json.loads(read_search(f"https://api.open-meteo.com/v1/forecast?{params}"))
    current = data["current"]
    return {
        "place": ", ".join(dict.fromkeys([place["name"], place["country"]])),
        "condition": WEATHER_CODES.get(current["weather_code"], "Condition unavailable"),
        "temperature": current["temperature_2m"],
        "feels_like": current["apparent_temperature"],
        "humidity": current["relative_humidity_2m"],
        "wind": current["wind_speed_10m"],
        "time": datetime.fromisoformat(current["time"]).strftime("%Y-%m-%d %H:%M"),
        "timezone": data["timezone"],
    }


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in {"/api/web-search", "/api/weather"}:
            self.send_error(404)
            return
        if self.headers.get_content_type() != "application/json":
            self.respond(415, {"error": "Expected application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError()
            query = json.loads(self.rfile.read(length))["query"]
            if not isinstance(query, str):
                raise ValueError()
            query = re.sub(r"\s+", " ", query).strip()
            if not 1 <= len(query) <= 300:
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            self.respond(400, {"error": "Send a search query of 1–300 characters."})
            return
        if self.path == "/api/weather":
            self.respond_weather(query)
            return
        try:
            provider, results = search(query)
        except ValueError as error:
            self.respond(502, {"error": str(error)})
        except (OSError, KeyError):
            self.respond(502, {"error": "Search provider unavailable. Try again later."})
        else:
            self.respond(200, {"provider": provider, "results": results})

    def respond_weather(self, location):
        try:
            weather = current_weather(location)
        except (OSError, ValueError, KeyError, TypeError):
            self.respond(502, {"error": "Current conditions are temporarily unavailable. Try again shortly."})
            return
        if weather is None:
            self.respond(404, {"error": "Location not found. Try a city name, optionally followed by a country."})
            return
        self.respond(200, weather)

    def respond(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
