# Publishing

Nothing here costs money or needs a card.

## The website: GitHub Pages

1. On GitHub, open **Settings > Pages** and set **Source** to **GitHub Actions**. This is needed once.
2. Open **Actions > Website** and choose **Run workflow**. Later pushes to `main` publish by themselves.

The address is `https://<your-name>.github.io/<repository>/`. The site is static
and scans text in the visitor's browser, so there is no server or database.

## The packages

The Python package is `llmsafeguard-ai` on PyPI (imported as `llmsafeguard`) and
the JavaScript one is `llmsafeguard` on npm. Pushing a version tag publishes both
through `.github/workflows/release.yml`, without any stored password.

Set this up once:

1. **PyPI:** under **Your account > Publishing**, add a GitHub publisher: project
   `llmsafeguard-ai`, owner `HitenAnand2207`, repository `LLMsafeguard`, workflow
   `release.yml`, environment left empty.
2. **npm:** run `npm login` and `npm publish` for the first version. Then, in the
   package's settings on npmjs.com, add a GitHub Actions trusted publisher with
   the same owner, repository and workflow, and allow `npm publish`. Do this just
   before the next release: npm drops it if it is not used within 2 days.

For each release, raise the version in `python/llmsafeguard/__init__.py` and
`package.json`, commit, then:

```sh
git tag v3.0.1
git push origin main v3.0.1
```

A published version can never be replaced, only followed by a new one.

## The proxy

Each developer can run `safeguard proxy` on their own machine. For a shared one:

```sh
docker build -t safeguard .
docker run -p 127.0.0.1:4141:4141 -v ./safeguard.json:/config/safeguard.json:ro safeguard
```

The proxy has no login, and anyone who can reach it can send requests through
it. Keep it on a private network, and use HTTPS in front of it if traffic leaves
the machine, because the apps' API keys pass through.
