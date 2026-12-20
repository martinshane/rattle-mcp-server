# Rattle MCP Server

Check whether a public GitHub pull request is open, merged or closed without merging.

This Model Context Protocol (MCP) server gives your AI assistant one read-only tool, `pr_status`. It queries GitHub directly, without a token. Pull request titles, descriptions and comments never become part of the tool's answer.

For example, ask your assistant:

> Did anthropics/rattle pull request 14 merge?

The tool returns `closed_unmerged` if GitHub still reports that the pull request closed without merging.

## Add it to your MCP client

You need Docker with Linux/amd64 support and outbound access to `api.github.com`. The native programs require an x86-64-v3-compatible processor, including AVX2.

### Claude Code

```bash
claude mcp add --transport stdio rattle -- docker run --rm -i --platform=linux/amd64 --read-only --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=32 --memory=512m ghcr.io/martinshane/rattle-mcp-server:0.1.0
```

### Claude Desktop or Cursor

Add this entry to your client's MCP configuration, merging it with any existing servers. Claude Desktop uses `claude_desktop_config.json`. Cursor supports `.cursor/mcp.json`.

```json
{
  "mcpServers": {
    "rattle": {
      "command": "docker",
      "args": [
        "run",
        "--rm",
        "-i",
        "--platform=linux/amd64",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--memory=512m",
        "ghcr.io/martinshane/rattle-mcp-server:0.1.0"
      ]
    }
  }
}
```

Restart the client or reload its MCP configuration. Docker downloads the image on first use. If your client has a short startup timeout, pull the image first.

```bash
docker pull --platform linux/amd64 ghcr.io/martinshane/rattle-mcp-server:0.1.0
```

The server needs no environment variables, credentials, mounted files or listening port. Keep `-i` and omit `-t`. The client communicates with the server over standard input and output.

### Tested combinations

| Host and container runtime | MCP client | Observed result |
|---|---|---|
| macOS 26.6 on Apple Silicon (M4 Pro), OrbStack 2.2.5 with Docker 29.8.2, linux/amd64 through Rosetta | Claude Code 2.1.236 | `closed_unmerged` for anthropics/rattle 14, `merged` for mikamika06/awesome-rattle 8, `open` for modelcontextprotocol/python-sdk 4169 (December 19, 2026) |
| Same host | Official MCP Python SDK 1.30.0 | The same three answers, `not_found` for an absent number and `invalid_arguments` for the repository `..`. Protocol versions 2025-11-25 and 2025-06-18 were both negotiated. |

The configuration examples describe standard stdio integration. The table records the combinations actually exercised.

### Tool arguments

```json
{"owner":"anthropics","repo":"rattle","number":14}
```

| Successful answer | Meaning |
|---|---|
| `open` | The pull request is open. |
| `closed_unmerged` | It closed without merging. |
| `merged` | It merged. |

| Error result | Meaning |
|---|---|
| `invalid_arguments` | An argument is missing, invalid or unexpected. |
| `not_found` | GitHub returned 404. The pull request may be missing or inaccessible. |
| `rate_limited` | The session limit was reached or GitHub reported a supported rate-limit response. |
| `unavailable` | The lookup could not produce a supported, consistent answer. |

Successful results contain one text item. Tool errors set `isError` to `true`. Invalid protocol messages can instead receive a JSON-RPC error.

## Why use a dedicated tool?

A pull request can contain arbitrary instructions in its title or description. An assistant checking whether it merged needs only a few facts.

This server reads the response, checks four fields, and passes three bytes to a separate program that produces the answer. For supported responses, changing the title, description, nested objects or other unrelated fields cannot change the successful result while the relevant facts stay the same.

The server sends the repository name, owner and pull request number to GitHub. GitHub also sees the network address of the caller. These lookups are subject to GitHub's service and usage policies.

## What is proved?

The native programs are written in [Rattle](https://github.com/anthropics/rattle). Their contracts and proofs are checked with AnTT.

| Program | Checked property |
|---|---|
| [Request planner](plan/) | Exactly the supported argument lines produce the corresponding GET request with the fixed host, path structure and headers. |
| [JSON projector](project/) | The requested number must match. Four root fields determine the three output bytes. |
| [HTTP interpreter](exchange/) | Supported HTTP responses produce the specified packet or error class. |
| [Classifier](kernel/) | Only three combinations of facts produce a status. |
| [Renderer](render/) | Each accepted packet produces exactly one of three specified byte strings. Their meaning as MCP result objects is reviewed and tested, not proved. |

The offline executables have no declared foreign axioms. Their executable guarantees rely on Rattle's trusted base, including the compiler, checker, definitions, build system and machine assumptions.

The [independence theorem](project/proofs/Orders.antt) covers two independently parsed response documents. Their field orders and unrelated contents may differ. Two valid merge timestamps may differ as long as timestamp presence, state, merge flag and requested number agree.

The guarantee applies within the supported input profile. Changing a field so that a response exceeds a size limit or becomes invalid can cause an error.

### The live trust boundary

The live program connects those checked components to a foreign HTTPS transport.

Rattle checks the live program's intermediate representation under one declared foreign axiom, `tls::ffi::https_exchange`. Its contract constrains the returned count and buffer. It leaves the response bytes unspecified.

The live source establishes the validated request and destination immediately before the transport call. The call site is also reviewed for its argument placement, ordering and call count.

**No theorem covers the linked live executable.**

The following components and assumptions remain trusted.

- The pinned toolchain image, Rattle compiler, AnTT checker, front end, definitions, build tools, caches and machine model.
- The foreign-code backend, generated adapters, linker, libc, Linux kernel, Docker and the host environment.
- `https_exchange.c`, BearSSL 0.6, DNS, socket behavior, clock, randomness and certificate validation using the three compiled anchors, ISRG Root X1, ISRG Root X2 and USERTrust ECC Certification Authority.
- CPython and the adapter in `server.py` and `policy.py`, including argument validation, process invocation, timeouts, rate limits and JSON-RPC serialization.
- GitHub's identity, availability and accuracy, including the association between a repository and its response. The projector independently checks the pull request number.

HTTP framing is checked on the received bytes. A successful result requires a self-delimited 200 response. Connection closure alone cannot supply the body boundary.

The transport implementation still requires a clean TLS exchange. Its actual network behavior and the origin of the received bytes remain outside the proof.

Rattle is a research language with documented limitations. See its [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md), the [HTTPS transport assumptions](https://github.com/martinshane/rattle-https-tls/blob/55aeaec520671e8db30a32089fd739899f76eb2f/TRUST.md) and the [design notes](DESIGN.md).

## Supported inputs and limits

- Public pull requests on `github.com` only.
- `owner` contains 1 to 39 ASCII letters, digits or hyphens.
- `repo` contains 1 to 100 ASCII letters, digits, dots, underscores or hyphens. The names `.` and `..` are excluded.
- `number` is a JSON integer from 1 through 2147483647.
- All three arguments are required. Additional arguments are rejected.
- The destination is always `api.github.com` on port 443. No authentication, configurable URLs, redirects or write operations are supported.

The adapter permits eight attempted lookups per rolling minute and 48 per rolling hour in one session. GitHub's normal unauthenticated primary limit is 60 requests per hour per IP address. Other applications and other server sessions may share that allowance. GitHub can also impose additional limits.

The HTTPS client uses TLS 1.2 with three compiled trust anchors. A certificate chain outside that policy causes an error. System certificate store changes do not extend the trust policy.

| Response limit | Maximum |
|---|---:|
| HTTP application bytes | 1,179,648 |
| Combined HTTP response heads | 16,384 bytes |
| Informational (1xx) responses before the final response | 8 |
| Decoded body | 1,048,576 bytes |
| JSON nesting | 128 containers |
| Header fields per head | 100 |
| Positive-size HTTP chunks | 4,096 |

Ordinary HTTP responses require an exact Content-Length or supported chunked framing. The server refuses close-delimited responses, conflicting framing, incomplete bodies, chunk extensions, nonempty trailers and surplus bytes. Bodyless HTTP statuses follow their own framing rules.

The complete JSON document must parse successfully. The decoded root names `number`, `state`, `merged` and `merged_at` must each occur exactly once. Escaped spellings count toward the same name. Nested fields cannot supply missing root values.

`number` must have the requested integer spelling. `state` must be `open` or `closed`, `merged` must be a Boolean, and `merged_at` must be null or a valid Gregorian UTC timestamp of the form `YYYY-MM-DDTHH:MM:SSZ`.

Contradictory facts produce `unavailable`. The server never guesses a status.

The adapter supports MCP protocol versions `2025-11-25` and `2025-06-18` over stdio. It echoes a supported version during initialization and offers `2025-11-25` otherwise. Clients that do not support the offered version should disconnect.

The adapter processes calls sequentially and accepts one JSON-RPC message per line. Batches are unsupported. Incoming messages may contain at most 65,536 bytes excluding the line feed.

Clients must use distinct request IDs throughout a session. The server remembers the most recent 4,096 IDs to detect duplicates with bounded memory. Longer sessions can continue.

Native I/O failure uses exit status 1 and can leave a correct prefix on stdout. The adapter discards stdout on every nonzero exit.

## Verify the source locally

Use a trusted checkout, Git, Bash, Docker with Linux/amd64 support, Python 3.12 or 3.13, `shasum`, and the standard Unix archive and comparison tools. The default development container requests four CPUs and 20 GiB of memory.

The build downloads pinned dependencies. The standard verification run makes no live pull request lookups.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt

mkdir -p .collab

git clone --no-checkout https://github.com/iluebbe/coilson.git .collab/coilson
git clone --no-checkout https://github.com/martinshane/rattle-https-tls.git .collab/https

docker pull --platform linux/amd64 ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137

bash verify.sh
```

The verification script imports dependency files from pinned Git objects. The toolchain image digest pins the build environment. The script also checks Rattle revision `3237c1496bb7566637d2bacf51c67d8c984d4e56` and the compiler's SHA-256.

`--config=recheck` selects `--define=checked=off`. This runs the normal proof checks for the logic and standard library instead of taking published prechecked results. Bazel can still reuse matching cached actions.

The script compares executables with their verdicts and checks the live axiom inventory byte for byte.

It also runs the Python reference tests and the official MCP Python SDK against a network-disabled fixture transport.

Use `JOBS=1 bash verify.sh` to serialize native build and test actions on a smaller machine. Memory requirements still depend on the largest individual proof.

### Build the runtime image

After verification:

```bash
docker build --platform linux/amd64 --network=none \
  --build-arg REVISION="$(git rev-parse HEAD)" \
  --build-arg VERSION=0.1.0 \
  -t rattle-mcp-server:local .
```

The Dockerfile packages the staged executables without recompiling them.

The image contains `/app/SHA256SUMS` and `/app/pr-live.verdict.axioms`. Compare the manifest with the corresponding CI artifact.

The [check workflow](.github/workflows/check.yml) retains each tested runtime image and its build record for seven days. The [release workflow](.github/workflows/release.yml) publishes the tested image for the tagged commit without rebuilding it.

Every branch push and pull request runs this verification on GitHub Actions. To publish, the release workflow selects a successful check of the tagged commit and pushes the image archive that check built and tested, after matching the archive against that check's build record. This binding relies on GitHub Actions and its artifact storage, which remain trusted.

```bash
docker run --rm --network=none --entrypoint python3 \
  rattle-mcp-server:local -BEs -c \
  'from pathlib import Path; print(Path("SHA256SUMS").read_text(), end="")'
```

For a deployment pinned to one image, replace the versioned image reference in your MCP configuration with the `ghcr.io/martinshane/rattle-mcp-server@sha256:...` reference printed by the release workflow.

### Optional live smoke test

The following command makes two real, unauthenticated requests to GitHub using the staged production programs.

```bash
RATTLE_LIVE_SMOKE=1 .venv/bin/python -B -m unittest -v test_live
```

The expected results are `merged` for `mikamika06/awesome-rattle` pull request 8 and `closed_unmerged` for `anthropics/rattle` pull request 14. GitHub availability, rate limits, certificate changes or changes to the public records can affect this test.

### Deliberate defects

The project tests whether selected mistakes actually break the proofs. The recorded baseline includes four classifier and framing defects, four renderer defects and eighteen request planner defects.

The [deliberate-defect catalog](MUTATIONS.md) records the individual checks, including changes to both code and specification, HTTP classification, JSON projection and the live transport boundary.

On the release candidate, all 74 new controls were rejected: 27 projection, 25 HTTP exchange, seven live proof, two foreign verdict, five source review and eight adapter test controls. The 26 baseline controls were rerun and rejected again, 100 in total.

```bash
MUTATIONS=1 bash verify.sh
```

These checks take substantially longer than a normal verification run.

## How this project was built

Shane Martin directed the design and acceptance criteria. Codex GPT-6.3 Astra wrote most of the native implementation and proofs. Claude reviewed and integrated the work. Builds, independent tests and deliberate defects provide the evidence for the claims recorded here.

## Credits and license

- [Rattle](https://github.com/anthropics/rattle) provides the language, verifier and native toolchain.
- [Coilson](https://github.com/iluebbe/coilson) provides the JSON reader.
- [Rattle HTTPS & TLS](https://github.com/martinshane/rattle-https-tls) provides URL parsing, HTTP response handling and the HTTPS transport.
- [BearSSL](https://bearssl.org/) provides TLS and certificate verification.
- [Model Context Protocol](https://modelcontextprotocol.io/specification/2025-11-25) defines the client protocol.

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
