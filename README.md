# Browser

A browser you and an agent use together: a Chrome tab whose page you see live in its panel and click, type
and navigate in, while the agent attached to it acts on it through its tools -- each action shown to you as it comes --
and is told what you do there. In Lighthouse's desktop app its pages are native ones laid over the panel; in a browser
tab, the screen of a headless Chrome of its own, streamed to the panel.

An app of [Lighthouse](https://github.com/ai-lighthouse-project/lighthouse) (`app.toml`: what it is, its tools, what it may do). Its
backend is the Python package `galaxia_browser` (`python -m galaxia_browser.backend`), its panel `panel/`.

It runs a Chrome, Chromium, Edge or Brave installed on the machine (its settings: which one, and whether
its own profile or your running Chrome).

## Install

From Lighthouse's Apps page, or:

```sh
lighthouse apps install https://github.com/ai-lighthouse-project/lighthouse-browser
```

Lighthouse shows what the app may do and asks before it installs it.

## Develop

A venv with Lighthouse and this app installed (Python 3.11 or newer), and the browser tests' Node packages (Node 22,
pnpm through corepack):

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install "galaxia @ git+https://github.com/ai-lighthouse-project/lighthouse"   # or: pip install -e ../Lighthouse
pip install -e .
corepack pnpm install --frozen-lockfile
corepack pnpm exec playwright install chromium firefox webkit
```

Lighthouse installed with `-e` from a checkout builds its platform's page when the platform first starts; build it once
before the browser tests: `node build.mjs` in the Lighthouse checkout. To try the app in a platform of your
own, add the folder holding this one to `GALAXIA_APPS_PATH` and restart the platform.

## Test

With the venv active (Lighthouse's `galaxia/testing/README.md` says how each works):

```sh
python -m unittest discover -s tests                                             # its Python tests
python -m galaxia_app.conformance --app . -- python -m galaxia_browser.backend   # its backend against the protocol
python -m galaxia.testing.lint_panels                                            # its panel, linted
corepack pnpm e2e                                                                # its browser tests: Chromium, Firefox, WebKit
```

`corepack pnpm e2e --project=firefox` runs one engine; `GALAXIA_E2E_PORT` sets the test platform's port.

## CI

`.github/workflows/tests.yml` runs all of these on each pull request and push to `main` (and by hand, against a
Lighthouse branch if given). Lighthouse's repository is private, so CI checks it out with a deploy key:

1. `ssh-keygen -t ed25519 -N "" -C galaxia-browser-ci -f galaxia_deploy_key`
2. In ai-lighthouse-project/lighthouse, Settings > Deploy keys: add `galaxia_deploy_key.pub`, read-only.
3. Here, Settings > Secrets and variables > Actions: a secret `GALAXIA_DEPLOY_KEY` holding `galaxia_deploy_key` (the
   private key). Then delete both files.

With the secret missing, a run says so in a notice and runs no tests.
