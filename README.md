# Ollama local agent lab

Docker Compose runs Ollama on `127.0.0.1:11435` with cloud features disabled. Models persist in the Compose volume across container restarts and `docker compose down`. On Apple Silicon with Docker Desktop, inference uses CPU.

## Start and verify

From this directory, with Docker Desktop running and Python 3 available:

```sh
docker compose up -d --wait
docker compose exec -T ollama ollama pull qwen3:4b
python3 smoke_test.py
```

[Qwen3 4B](https://ollama.com/library/qwen3%3A4b) is Apache 2.0 licensed, supports tool calling, and requires a download of about 2.5 GB. The smoke test asks the model to look up stock in a mock inventory, feeds back the tool result, and checks the final answer. The test uses Python's standard library.

## Connect an agent

| Setting | Value |
| --- | --- |
| Native Ollama base URL | `http://127.0.0.1:11435` |
| OpenAI-compatible base URL | `http://127.0.0.1:11435/v1` |
| Model | `qwen3:4b` |
| API key if required by the client | `ollama` |

See [Ollama's OpenAI compatibility docs](https://docs.ollama.com/api/openai-compatibility) and [tool-calling examples](https://docs.ollama.com/capabilities/tool-calling).

Use `docker compose logs -f ollama` to inspect logs and `docker compose down` to stop the lab. If you need a different host port, run `OLLAMA_PORT=11436 docker compose up -d --wait` and use `python3 smoke_test.py --url http://127.0.0.1:11436`. Set `OLLAMA_IMAGE` to a specific tag or digest if you want a reproducible server version.

## Browser chat

Open http://127.0.0.1:8085 after starting Compose. The site shows installed
models and their parameter counts. Use **New conversation** to start a separate
thread, or select a previous thread in the sidebar to continue it. History is
saved in this browser for this URL. Press Shift+Enter for a new line.

The chat service listens only on localhost and proxies chat requests to Ollama
over the Compose network. Set `OLLAMA_CHAT_PORT` if port 8085 is occupied.

### Choose an Ollama backend

Use the **Backend** picker to switch between **Docker Ollama** and **Native
Ollama (Metal)**. The model list and parameter count come from the selected
backend. Conversations remember their backend. The native app and the Docker
container each have their own installed models.

On an Apple Silicon Mac, open Ollama.app to use its Metal backend. Docker
Desktop reaches the app through `host.docker.internal`. To use only the web UI
with the Mac app, run `docker compose up -d chat`.

To configure the backend URLs and ports, add the desired overrides to a
`.env` file in this directory. These are the defaults:

```dotenv
OLLAMA_DOCKER_URL=http://ollama:11434
OLLAMA_NATIVE_URL=http://host.docker.internal:11434
```

Use a base URL reachable from the chat container, without a trailing slash or
`/api` suffix. `127.0.0.1` inside that container refers to the chat container
itself. After changing either URL, run `docker compose up -d chat`. The
`OLLAMA_PORT` setting controls the Docker API's published host port separately.

### Search the web

Check **Search the web** in the composer, choose a tool-capable model, and send
a question. The local model can request up to two searches. The chat app sends
those search queries to the provider and includes the returned source links
with the answer. Leave the checkbox off for regular local chat.

The default provider is DuckDuckGo Lite, with a Wikipedia-only fallback when
DuckDuckGo blocks automated requests. For general web results through a
supported API, set `BRAVE_SEARCH_API_KEY` in the project's `.env` and run
`docker compose up -d chat`. Keep the key out of version control.

### Date and time

Every chat request includes the browser's current date, time, and timezone for
the model to interpret relative dates. Ask **What time is it in Taipei?** or
**What is the current date and time?** for a direct answer from the browser.
Use an IANA name such as `Europe/Paris` for cities without a built-in shortcut.

Models that advertise tool support can call `get_current_time` during chat.
Its optional `timezone` argument accepts an IANA timezone or `UTC`. Omit it
for the browser's timezone. The clock features work with web search off and
make no external requests.
