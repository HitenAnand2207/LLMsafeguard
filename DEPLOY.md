# Publishing

Nothing here costs money or needs a card.

## The website: GitHub Pages

1. On GitHub, open **Settings > Pages** and set **Source** to **GitHub Actions**. This is needed once.
2. Open **Actions > Website** and choose **Run workflow**. Later pushes to `main` publish by themselves.

The address is `https://<your-name>.github.io/<repository>/`. The site is static
and scans text in the visitor's browser, so there is no server or database.

## The packages

People can already install from GitHub. To offer `pip install llmsafeguard` and
`npm install llmsafeguard` you need free accounts on PyPI and npm:

```sh
python -m pip install build twine
python -m build
python -m twine upload dist/*
npm publish
```

Raise the version in `python/llmsafeguard/__init__.py` and `package.json` first.

## The proxy

Each developer can run `safeguard proxy` on their own machine. For a shared one:

```sh
docker build -t safeguard .
docker run -p 127.0.0.1:4141:4141 -v ./safeguard.json:/config/safeguard.json:ro safeguard
```

The proxy has no login, and anyone who can reach it can send requests through
it. Keep it on a private network, and use HTTPS in front of it if traffic leaves
the machine, because the apps' API keys pass through.
