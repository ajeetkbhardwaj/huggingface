#!/usr/bin/env python3
"""Synchronise Hugging Face models, datasets and spaces into a static archive.

Uses the public HuggingFace API to fetch up-to-date data and generates
HTML files with card grids and client-side search.

Run:
    conda run -n aisystem python scripts/sync_hf.py
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import requests

BASE = "https://huggingface.co/api"
HF_USER = os.getenv("HF_USERNAME", "ajeet9843")


def fetch_hf_json(url):
    """GET JSON from HuggingFace API with retries and error handling."""
    last_err = None
    for attempt in range(6):
        try:
            resp = requests.get(url, timeout=(15, 90))
        except requests.RequestException as exc:
            last_err = exc
            if attempt == 5:
                raise RuntimeError("HF request failed after retries: {}: {}".format(url, exc)) from last_err
            time.sleep(min(2 ** attempt, 30))
            continue
        if resp.status_code in (403, 429):
            if attempt == 5:
                try:
                    payload = resp.json()
                    msg = str(payload.get("message", "")) + " " + str(payload.get("detail", ""))
                except Exception:
                    msg = resp.text[:200]
                raise RuntimeError("HF API rate-limited or forbidden after retries: {} — {}".format(url, msg)) from last_err
            reset = int(resp.headers.get("X-RateLimit-Reset", time.time() + 60))
            time.sleep(max(1, min(reset - int(time.time()) + 2, 180)))
            continue
        if resp.status_code >= 400:
            if attempt == 5:
                try:
                    payload = resp.json()
                    msg = str(payload.get("message", "")) + " " + str(payload.get("detail", ""))
                except Exception:
                    msg = resp.text[:200]
                raise RuntimeError("HF API error {}: {}".format(resp.status_code, msg)) from last_err
            time.sleep(min(2 ** attempt, 30))
            continue
        resp.raise_for_status()
        return resp.json()
    raise RuntimeError("HF request failed after retries: {}: {}".format(url, last_err))


def fetch_hf_readme(repo_id):
    """Fetch README content from a HuggingFace model/dataset space repo."""
    # Try the /raw/main/README.md path
    raw_url = "https://huggingface.co/{}/raw/main/README.md".format(repo_id)
    try:
        resp = requests.get(raw_url, timeout=(15, 90), headers={"Accept": "text/plain"})
        if resp.status_code == 200:
            return resp.text[:3000]  # truncate for display
    except Exception:
        pass
    # Fallback: try .md at root
    raw_url2 = "https://huggingface.co/{}/README.md".format(repo_id)
    try:
        resp = requests.get(raw_url2, timeout=(15, 90), headers={"Accept": "text/plain"})
        if resp.status_code == 200:
            return resp.text[:3000]
    except Exception:
        pass
    return None


def normalize_model(m):
    """Normalise a model API response into a serialisable dict."""
    card_data = m.get("cardData") or {}
    repo_id = m.get("id") or m.get("modelId")
    readme = fetch_hf_readme(repo_id) or ""
    return {
        "id": repo_id,
        "title": card_data.get("model_name") or repo_id,
        "sdk": card_data.get("library_name") or m.get("library_name") or m.get("pipeline_tag") or "",
        "tags": m.get("tags") or [],
        "downloads": m.get("downloads", 0),
        "likes": m.get("likes", 0),
        "lastModified": m.get("lastModified"),
        "createdAt": m.get("createdAt"),
        "description": card_data.get("short_description") or "",
        "readme": readme,
    }


def normalize_dataset(d):
    """Normalise a dataset API response."""
    card_data = d.get("cardData") or {}
    repo_id = d.get("id")
    readme = fetch_hf_readme(repo_id) or ""
    return {
        "id": repo_id,
        "title": card_data.get("name") or (d.get("id") or ""),
        "tags": d.get("tags") or [],
        "pipeline_tag": d.get("pipeline_tag") or "",
        "downloads": d.get("downloads", 0),
        "likes": d.get("likes", 0),
        "lastModified": d.get("lastModified"),
        "createdAt": d.get("createdAt"),
        "description": card_data.get("short_description") or "",
        "readme": readme,
    }


def normalize_space(s):
    """Normalise a space API response."""
    card_data = s.get("cardData") or {}
    runtime = s.get("runtime") or {}
    domains = runtime.get("domains") or []
    domain = domains[0].get("domain") if domains else ""
    repo_id = s.get("id")
    readme = fetch_hf_readme(repo_id) or ""
    return {
        "id": repo_id,
        "title": card_data.get("title") or s.get("id", ""),
        "sdk": card_data.get("sdk") or s.get("sdk") or "",
        "sdk_version": card_data.get("sdk_version") or "",
        "tags": s.get("tags") or [],
        "likes": s.get("likes", 0),
        "lastModified": s.get("lastModified"),
        "createdAt": s.get("createdAt"),
        "short_description": card_data.get("short_description") or "",
        "runtime_stage": runtime.get("stage", ""),
        "domain": domain,
        "readme": readme,
    }


def generate_html(models, datasets, spaces, output_path, username=HF_USER):
    """Generate the index.html page with grids and search support.

    Returns the search_index list for client-side use.
    """
    models_cards = [normalize_model(m) for m in (models or [])]
    datasets_cards = [normalize_dataset(d) for d in (datasets or [])]
    spaces_cards = [normalize_space(sp) for sp in (spaces or [])]

    # Build search index
    search_index = []
    for m in models_cards:
        search_index.append({
            "type": "model", "id": m["id"], "title": m["title"],
            "text": " ".join([m.get("sdk", ""), m.get("description", ""), " ".join(m.get("tags", []) )]).lower(),
        })
    for d in datasets_cards:
        search_index.append({
            "type": "dataset", "id": d["id"], "title": d["title"],
            "text": " ".join([d.get("pipeline_tag", ""), d.get("description", ""), " ".join(d.get("tags", []) )]).lower(),
        })
    for sp in spaces_cards:
        search_index.append({
            "type": "space", "id": sp["id"], "title": sp["title"],
            "text": " ".join([sp.get("sdk", ""), sp.get("short_description", ""), " ".join(sp.get("tags", []) )]).lower(),
        })

    # Build card HTML items
    model_items_lines = []
    for m in models_cards:
        # Truncate description for the card preview
        desc_preview = m.get("description", "")[:80]
        readme_badge = ""
        if m.get("readme"):
            readme_badge = '<span class="tag-light" title="README available">📄</span>'
        item = '<div class="entry"><h3><a href="https://huggingface.co/{0}" target="_blank">{1}</a></h3><div class="muted">{2} {3}</div><p>{4}…</p></div>'.format(
            m["id"], m["title"], m.get("sdk", ""), readme_badge, desc_preview)
        model_items_lines.append(item)
    model_items = "".join(model_items_lines)

    dataset_items_lines = []
    for d in datasets_cards:
        desc_preview = d.get("description", "")[:80]
        readme_badge = ""
        if d.get("readme"):
            readme_badge = '<span class="tag-light" title="README available">📄</span>'
        item = '<div class="entry"><h3><a href="https://huggingface.co/{0}" target="_blank">{1}</a></h3><div class="muted">{2} {3}</div><p>{4}…</p></div>'.format(
            d["id"], d["title"], ", ".join(d.get("tags", [])[:3]), readme_badge, desc_preview)
        dataset_items_lines.append(item)
    dataset_items = "".join(dataset_items_lines)

    space_items_lines = []
    for sp in spaces_cards:
        desc_preview = sp.get("short_description", "")[:80]
        readme_badge = ""
        if sp.get("readme"):
            readme_badge = '<span class="tag-light" title="README available">📄</span>'
        item = '<div class="entry"><h3><a href="https://hf.space/{0}" target="_blank">{1}</a></h3><div class="muted">{2} {3}</div><p>{4}…</p></div>'.format(
            sp.get("domain", ""), sp["title"], sp.get("sdk", ""), readme_badge, desc_preview)
        space_items_lines.append(item)
    space_items = "".join(space_items_lines)

    # Render the full HTML page using .format on a template string
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Hugging Face Archive — {username}</title>
  <link rel="stylesheet" href="/huggingface/assets/css/styles.css">
</head>
<body>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="/huggingface/">
      <span class="brand-name">Hugging Face Archive</span>
      <span class="brand-description">Public models, datasets & spaces</span>
    </a>
    <nav class="main-nav" aria-label="Main navigation">
      <a href="/huggingface/">Home</a><a href="/huggingface/models">Models</a><a href="/huggingface/datasets">Datasets</a><a href="/huggingface/spaces">Spaces</a>
    </nav>
  </div>
</header>
<main class="wrap page-main">
  <section class="search-section" aria-labelledby="search-title">
    <h2 id="search-title">Search the archive</h2>
    <label class="sr-only" for="hf-search">Search titles, tags and descriptions</label>
    <input id="hf-search" class="search-input" type="search" placeholder="Search models, datasets, spaces…" autocomplete="off">
    <div id="search-results" class="search-results" aria-live="polite"></div>
  </section>
  <section class="section-block"><div class="section-heading"><div><p class="eyebrow">MODELS</p><h2>Model Gallery</h2></div></div><div id="models-grid" class="grid">{model_items}</div></section>
  <section class="section-block"><div class="section-heading"><div><p class="eyebrow">DATASETS</p><h2>Dataset Index</h2></div></div><div id="datasets-grid" class="grid">{dataset_items}</div></section>
  <section class="section-block"><div class="section-heading"><div><p class="eyebrow">SPACES</p><h2>Interactive Apps</h2></div></div><div id="spaces-grid" class="grid">{space_items}</div></section>
</main>
<footer class="site-footer">
  <div class="wrap footer-inner"><p><strong>Hugging Face Archive</strong> — published from <a href="https://huggingface.co/{username}">@{username}</a>.</p><p><a href="/huggingface/status">Archive status</a> · <a href="https://huggingface.co/{username}">Profile</a></p></div>
</footer>
<script src="/huggingface/assets/js/app.js"></script>
<script>window.HF_SEARCH_INDEX = {json_search_index};window.HF_MODELS = {json_models_cards};window.HF_DATASETS = {json_datasets_cards};window.HF_SPACES = {json_spaces_cards};</script>
</body>
</html>""".format(
        username=username,
        model_items=model_items,
        dataset_items=dataset_items,
        space_items=space_items,
        json_search_index=json.dumps(search_index),
        json_models_cards=json.dumps(models_cards),
        json_datasets_cards=json.dumps(datasets_cards),
        json_spaces_cards=json.dumps(spaces_cards),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return search_index


def main(argv=None):
    parser = argparse.ArgumentParser(description="Synchronise Hugging Face models/datasets/spaces into static archive")
    parser.add_argument("--username", default=HF_USER, help="HF username to synchronise")
    parser.add_argument("--baseurl", default="/huggingface", help="Base URL for the site")
    parser.add_argument("--dry-run", action="store_true", help="Only print what would be fetched, don't write files")
    args = parser.parse_args(argv)
    username = args.username

    models_url = "{}/models?author={}&limit=100".format(BASE, username)
    datasets_url = "{}/datasets?author={}&limit=100".format(BASE, username)
    spaces_url = "{}/spaces?author={}&limit=100".format(BASE, username)

    print("Fetching models for {}...".format(username))
    models = fetch_hf_json(models_url)
    print("  -> {} models".format(len(models)))

    print("Fetching datasets for {}...".format(username))
    datasets = fetch_hf_json(datasets_url)
    print("  -> {} datasets".format(len(datasets)))

    print("Fetching spaces for {}...".format(username))
    spaces = fetch_hf_json(spaces_url)
    print("  -> {} spaces".format(len(spaces)))

    if args.dry_run:
        print("\nDry-run: would generate html with {} models, {} datasets, {} spaces".format(len(models), len(datasets), len(spaces)))
        return 0

    output_path = Path("/Users/ajeetkumar/Developer/OfficialSites/huggingface/index.html")
    search_index = generate_html(models, datasets, spaces, output_path, username)
    print("Generated {}".format(output_path))

    data_dir = Path("/Users/ajeetkumar/Developer/OfficialSites/huggingface/_data")
    data_dir.mkdir(exist_ok=True)
    (data_dir / "hf-search-index.json").write_text(json.dumps(search_index, indent=2), encoding="utf-8")
    print("Wrote {}".format(data_dir / "hf-search-index.json"))

    manifest = {
        "username": username,
        "synced_at": dt.datetime.utcnow().isoformat() + "Z",
        "models_count": len(models),
        "datasets_count": len(datasets),
        "spaces_count": len(spaces),
    }
    (data_dir / "hf-sync-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Wrote {}".format(data_dir / "hf-sync-manifest.json"))

    return 0


if __name__ == "__main__":
    sys.exit(main())