# Contributing

Thank you for helping. By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

You need Python 3.10+ and Node 20+.

```sh
python -m venv .venv
.venv/Scripts/activate        # on macOS and Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
npm test
```

The website: `cd site`, then `npm install` and `npm run dev`.

## Where things are

| Path | What it is |
| --- | --- |
| `python/llmsafeguard/rules.json` | Every pattern, for both languages |
| `python/llmsafeguard/engine.py`, `session.py` | Finding values; labels and tool limits |
| `python/llmsafeguard/proxy.py`, `mcp.py`, `cli.py` | The proxy, the MCP wrapper and the command |
| `js/index.js` | The same engine and sessions in JavaScript |
| `tests/cases.json` | Cases that both languages must pass |
| `site/` | The website |

## Add or change a rule

1. Edit `rules.json`. Write patterns that mean the same in Python and JavaScript, and name a group `value` to hide only that part.
2. Add cases to `tests/cases.json`: one that must match, and one that looks similar but must not.
3. Run `npm run sync-rules`, then both test suites.

Only use made-up values, and avoid patterns that slow down badly on long input.
If you change `engine.py` or `session.py`, make the same change in `index.js`.

## Pull requests

Keep each one to a single change, with a test. Use messages such as
`feat: detect Brazilian CPF numbers` or `fix: ignore version numbers`.
