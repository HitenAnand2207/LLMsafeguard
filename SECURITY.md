# Security

## Report a problem

Please report privately through a
[GitHub security advisory](https://github.com/HitenAnand2207/LLMsafeguard/advisories/new),
not in a public issue. Say what happens, how to repeat it and which version you use.

Report privately:

- a way to get a hidden value into a tool or link that should not receive it
- a value written to a log, or sent to the wrong provider
- a way for a website or another machine to use a proxy running on `127.0.0.1`

A value or an attack that is simply not recognised is a normal
[issue](https://github.com/HitenAnand2207/LLMsafeguard/issues). Use a made-up example.

The latest version on `main` receives fixes.

## How it handles data

- Real values stay in memory, in the session that hid them. They are written to disk only by `redact --map`, or by your own code with `export()`. Treat both as secrets.
- The library makes no network requests. The proxy contacts only the provider named in the path, and there is no usage tracking.
- The proxy listens on `127.0.0.1` by default, refuses requests from websites, and passes your API key on without storing it. It has no login, so do not expose it to the internet.
- The website scans in the browser and sends nothing.
