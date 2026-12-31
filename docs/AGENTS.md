# DuckBlood Documentation (Bloody)

In-repo documentation site built with [Bloody](https://bloodydocs.com/) (`bloody.json` + Markdown in `content/docs/`).

## Verification Gate

Run `just docs-check` (`cd docs && bloody check --strict`) before committing any docs change.
Run `just docs-build` (`cd docs && bloody build --strict`) to generate static HTML, client search, and `llms.txt` under `docs/out/` (gitignored).
Run `just docs-dev` to preview locally at `http://localhost:3000/docs`.

## Conventions

- Every page under `content/docs/` starts with YAML frontmatter (`title` and `description`), and body headings start at `##`.
- Link between pages by relative `.md` file path (e.g., `[Architecture](./architecture/index.md)`).
- Keep `meta.json` in each folder in sync with sidebar order.
- Use Bloody colon components (`:::tip`, `:::note`, `:::warning`, `:::cards`, `:::tabs`, `:::steps`, `:::files`) and `mermaid` code fences.
