# Studex Phone Factory — existing OCTOPODA Operator review

Base: authorized existing OCTOPODA checkout, commit f3a5c2344d3c0dddd4d53a7700d56582c7ae2a79. Target: apps/octopoda-command-deck/fleet.js (existing Operator workbench, not a new dashboard). This draft adds/updates FoneClaw, PhoneBox, GameNative, Antigravity Mobile, code-server, Orca, Colab and PrivateLM. It preserves the existing design and private endpoint validation. Native companions have setup links and no misleading endpoint fields. No live integrations, device installs or deployment. JavaScript syntax, eight launcher renders and endpoint guard tests passed in a mocked Node environment; phone visual/permission tests remain pending.

## Safe device layout

- Samsung Fold: primary agent and coding desk. Antigravity Mobile where Android 14+; Orca/Herdr remote sessions; authenticated code-server; GameNative for one supported owned game; FoneClaw Lite voice and status initially.
- Pixel 3 XL: always-on lightweight PhoneBox monitoring/agent quota panel. Use Antigravity web on older Android; native app requires Android 14+. Do not assume the Pixel was upgraded. Use FoneClaw Lite only if compatible and desired; prioritize existing Hermes/OpenClaw and storage over heavy gaming or extra models.
- Existing MacBook/Lenovo/VM hosts run the agents and rendering; the phones are clients, not a new permanent GPU server. Colab runs short official CLI jobs and is stopped after each result.

## Install using official sources

- Antigravity: https://antigravity.google/product/antigravity-mobile/
- Antigravity web: https://antigravity.google.com/
- GameNative: https://gamenative.app/ (official Google Play/APK links and compatibility checker)
- FoneClaw: https://www.foneclaw.ai/download.html (Lite from Play where available; Full APK only if specifically needed)
- PhoneBox: https://github.com/ersinkoc/phonebox/releases/latest (official host and Android releases; avoid copycat installers)
- Code-server: https://coder.com/docs/code-server/termux
- Colab: https://colab.research.google.com/
- Orca: https://orca.dev/

### Termux code-server (phone-local)

Keep current agents, packages, vault and configs intact. First run on each phone:

```sh
getprop ro.build.version.release
df -h "$HOME"
command -v code-server || true
command -v hermes || true
command -v openclaw || true
```

If enough space and no existing code-server, the vendor documents the Termux User Repository path:

```sh
pkg install tur-repo
pkg install code-server
code-server --bind-addr 127.0.0.1:8080
```

Open http://127.0.0.1:8080 on that same phone and use its locally configured password. Do not use `--auth none`, bind 0.0.0.0 or expose the terminal publicly. Do not paste config.yaml, credentials or codes in chat. Do not run the old Pastebin blanket upgrades, remote AnLinux installer, outdated v4.22.1 tarball or bashrc modifications. Native Termux extensions can be limited; prefer existing remote code-server on a private Tailscale host for heavier builds.

### Antigravity and private host pairing
Sign in on the official mobile/web application and the host with the same Google account. Pair from Settings → Environments → Remote Control on the trusted workstation, keeping biometric requirements on. On supported hosts check the documented `agy remote-control status`; no new external exposure. When the user authorizes compute, Orca can run Antigravity in an isolated workspace, install the official Colab plugin and dispatch bounded GPU jobs via the official Colab CLI. No native Colab-Orca socket or paid GPU allocated.

### PhoneBox and FoneClaw
First pair PhoneBox's existing trusted desktop agent with the Pixel by official local Wi-Fi/USB/browser panel, read-only. Watch CPU/RAM/disk, quotas, sessions. No approval hooks, macros, remote shell or media access by default. Only use authenticated private tailnet URLs on the Operator's local URL field; avoid tokenized URLs and do not save credentials.
FoneClaw Lite is a separate native companion, not a remote agent with guaranteed API. Test phone status first. Full Accessibility, notification/call/message access, screen capture and external plugins need a deliberate permission decision on-device; leave auto-approval off. Any sends, calls, purchases, deletions and settings changes stay human-confirmed. A model endpoint must be scoped and authenticated; no credentials in browser storage.
GameNative runs on-device; sign in directly to game stores, test a legal owned game on the Fold before scaling. Game compatibility and Pixel performance are unverified.

## Acceptance
1. PhoneBox shows an actual host timestamp and one telemetry reading.
2. Antigravity shows the authorized paired host, a real isolated coding session and approval controls.
3. code-server opens same-phone loopback or authenticated Tailscale URL, without impacting existing Termux agents.
4. FoneClaw answers device status; no sensitive permission or external action by default.
5. GameNative starts one owned supported game without credentials ever entering Studex logs.
6. Existing Office design stays intact; patch review, Android APK/device deployment, public exposure and external actions remain owner-gated.

Patch is for review only. Apply against the exact current checkout after diff review; do not directly push main.


## PrivateLM client (DF-31)

Upstream: https://github.com/orailnoor/cross-platform-llm-client
Pinned source: 8a5f3b0c0ca8c2108b76ac9619fe5faf6a6a098e. Its custom provider appends /chat/completions to a configured API root. Use a synthetic prompt and mock or disposable limited key against an authenticated private Model House/LiteLLM route only. Do not enter live cloud keys until secure storage is verified. Upstream's Hive key storage is not ciphered in the inspected source. A separate cluster test release is not needed for this client test. Review separate dependency licensing before bundling source.
Acceptance: trusted build, actual selected model, one matched streamed response and usage receipt; no production credentials or client data.

PhoneBox upstream browser demo https://ersinkoc.github.io/phonebox/ uses simulated data. The paired browser panel is a legitimate zero-APK read-only pilot with an existing desktop agent; do not expose the settings port. FoneClaw Lite is a distinct edition and lacks cross-app Accessibility, overlays, and APK extensions; Full requires separate permission decisions.

The existing Operator patch is a review-only integration, not a standalone app. No private endpoints or secrets are included. Orgo supplies cloud computers; Orca orchestrates coding agents. The older deck may still display an Orgo / ORCA label; clarify it in the integration review.
