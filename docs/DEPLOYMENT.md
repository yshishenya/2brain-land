# Deployment

## Release trigger

Production deployment is intentionally tag-based. Create and push a CalVer tag:

```bash
git tag v2026.08.20.1
git push origin v2026.08.20.1
```

The release workflow validates the site, uploads `site/`, `nginx/`, and `docker-compose.yml` to a release directory, recreates the pinned Nginx container, checks `/healthz`, checks `https://2brain.pro/`, and then marks the release as current.

## GitHub Actions secrets

The `production` environment requires:

- `DEPLOY_HOST` — production SSH host;
- `DEPLOY_USER` — deployment user;
- `DEPLOY_SSH_KEY` — private key for the dedicated GitHub Actions deploy key;
- `DEPLOY_KNOWN_HOSTS` — pinned SSH host key lines from `ssh-keyscan`.

Secrets are configured in GitHub and are never committed to this repository.

## Rollback

Re-run Compose against a previous directory on the production host:

```bash
docker compose -f /opt/projects/2br_land/releases/<commit-sha>/docker-compose.yml up -d --force-recreate
```

The host Nginx and Certbot configuration are outside the release bundle and are not modified by the release workflow.

## Caching and versioned files

Files linked as `?v=N` (CSS, JS, images) are cached by browsers for one year. When you change such a file, bump `N` in every HTML page that links to it, otherwise visitors keep the old copy. Fonts are cached for a year without a version. The HTML pages are never cached.

## Dates that search engines read

When you change the content of a page, set the same date in three places: `dateModified` in the page's JSON-LD (`WebPage`), `<lastmod>` in `site/sitemap.xml`, and bump the `?v=` of the files you changed. `scripts/validate_site.py` fails if `dateModified` and `lastmod` differ.

## New public page

A new page needs five things, and `scripts/validate_site.py` checks them: an entry in `PAGES` and `OG_IMAGES` in the validator, the same URL in `site/sitemap.xml` and `site/llms.txt`, a link in the main menu on every page, an FAQ block `<section id="faq">` that matches its `FAQPage` JSON-LD, and `dateModified` equal to the sitemap `lastmod`.

## IndexNow

`site/<key>.txt` holds the IndexNow key for Bing and Yandex. The file must stay at the site root, because search engines read it to confirm the key belongs to the site.

