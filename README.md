# Ollama local agent lab

Ollama Lab helps you compare running the same model on an Apple Silicon Mac
with Docker Ollama on CPU and native Ollama with Metal GPU acceleration. Use
the same browser chat interface, model tag, and prompts to see how response
times differ, and check processor usage with `ollama ps`. The repository
includes a Docker Compose stack for containerized Ollama with persistent model
storage, a browser UI with a backend picker, a web search service that adds
source links to chat replies, and Python smoke tests for both backend routes
and web search. It also documents how to install and run the native server
on macOS.

## Start Docker Ollama and the UI

Run from the repository root with Docker Desktop running. Python 3 is used for
the tests.

```sh
docker compose up -d --wait
docker compose exec -T ollama ollama pull qwen3:4b
```

Open [Ollama Lab](http://127.0.0.1:8085/). [Qwen3 4B](https://ollama.com/library/qwen3%3A4b)
supports tool calling and takes about 2.5 GB per installation. Docker and native
Ollama store their models separately.

## Start native Ollama on macOS

### Set up Ollama with Homebrew

On Apple Silicon, with Homebrew and Docker Desktop installed:

1. Install Ollama and start it as a background service. Homebrew also registers
   it to start when you log in. Quit Ollama.app or stop any existing
   `ollama serve` process first if it already listens on port 11434.
   [Homebrew Ollama formula](https://formulae.brew.sh/formula/ollama)

   ```sh
   brew install ollama
   brew services start ollama
   brew services list
   ```

2. List the native server's installed models, download Qwen3 4B, and check
   that it appears in the list. These commands target the native server on
   `127.0.0.1:11434` by default.

   ```sh
   ollama list
   ollama pull qwen3:4b
   ollama list
   ```

3. From the repository root, start the UI and search service if they are
   stopped.

   ```sh
   docker compose up -d chat
   ```

   Open [Ollama Lab](http://127.0.0.1:8085/), select **Native Ollama (Metal)**
   and `qwen3:4b`, then send a test prompt. The UI connects to the Mac
   through Docker Desktop's `host.docker.internal` address.

Use `brew services stop ollama` to stop the Homebrew service.

### Run Ollama in the foreground

For a temporary session, stop the Homebrew service if it is running, then
leave this command running in a separate Terminal window.

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

You can also use Ollama.app as the native server. Once your server is running,
use the same model download and UI steps above.

## Run the smoke tests

The automated tests use Python's standard library and the running services.
Use a tool-capable model. The defaults are the UI on port 8085 and
`qwen3:4b` installed on both backends.

```sh
# Direct Docker API. Checks a two-turn inventory tool call.
python3 smoke_test.py

# UI proxy. Checks the home page, model list and metadata, streamed chat,
# and the inventory tool call through each backend route.
python3 -m unittest -v test_ui

# Also send a public test query to the configured web search provider.
OLLAMA_TEST_WEB_SEARCH=1 python3 -m unittest -v test_ui
```

To test a single backend, run `python3 -m unittest -v test_ui.UIProxyTests.test_docker_backend`
or `python3 -m unittest -v test_ui.UIProxyTests.test_native_backend`.
Set `OLLAMA_UI_URL` if the UI uses a different port, or `OLLAMA_TEST_MODEL`
to test a different installed model.

### Verify in the browser

1. Start a **New conversation**, select **Docker Ollama** and `qwen3:4b`, and
   ask it to reply with exactly `DOCKER_OK`.
2. Start another conversation, select **Native Ollama (Metal)** and
   `qwen3:4b`, and ask it to reply with exactly `NATIVE_OK`.
3. Run these commands shortly after the replies to check where the models ran.

   ```sh
   docker compose exec -T ollama ollama ps
   OLLAMA_HOST=127.0.0.1:11434 ollama ps
   ```

   For the Apple Silicon setup tested here, Docker reported `100% CPU` and
   native Ollama reported `100% GPU`.
4. In a new Docker conversation, enable **Search the web** and ask for the
   official website of Singapore's National Library Board. Check that the
   reply includes a **Search results** section with clickable source links.

## Connect an agent

| Setting | Value |
| --- | --- |
| Docker Ollama API base URL | `http://127.0.0.1:11435` |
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
`docker compose up -d chat`. The repository ignores local `.env` files.

### Date and time

Every chat request includes the browser's current date, time, and timezone for
the model to interpret relative dates. Ask **What time is it in Taipei?** or
**What is the current date and time?** for a direct answer from the browser.
Use an IANA name such as `Europe/Paris` for cities without a built-in shortcut.

Models that advertise tool support can call `get_current_time` during chat.
Its optional `timezone` argument accepts an IANA timezone or `UTC`. Omit it
for the browser's timezone. The clock features work with web search off and
make no external requests.

## Troubleshooting

- **Native model list works but inference fails with a Metal command-queue
  error.** Start Ollama from your normal macOS Terminal, then send a prompt and
  check the processor reported by `ollama ps`.
- **Web search returns HTTP 502 with a certificate verification error.** The
  search container needs the CA used by your network if HTTPS inspection is
  enabled. Use a CA supplied by your network administrator or already trusted
  by your Mac. For a persistent local configuration, create a PEM bundle that
  includes the container's public roots and that CA. Mount it read-only in the
  search service using a local `compose.override.yaml`.

  ```sh
  docker compose exec -T search cat /etc/ssl/cert.pem > search-ca-bundle.pem
  cat /path/to/approved-network-ca.pem >> search-ca-bundle.pem
  ```

  ```yaml
  services:
    search:
      environment:
        SSL_CERT_FILE: /etc/ollama-lab/search-ca-bundle.pem
      volumes:
        - ./search-ca-bundle.pem:/etc/ollama-lab/search-ca-bundle.pem:ro
  ```

  Apply the override with `docker compose up -d search`, then run the live
  search test again. The override and PEM files are ignored by Git.

## License

Ollama Lab is released under the [MIT License](LICENSE). The vendored
markdown-it library retains its [upstream license](web/vendor/markdown-it-LICENSE).
Ollama, model weights, and container images are obtained separately under their
respective licenses.
