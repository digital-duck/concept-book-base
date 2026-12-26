# concept-book-base

Template repo for concept-book apps — a web portal for exploring a knowledge domain
through an interactive concept graph, powered by the [SPL.py](https://github.com/digital-duck/SPL.py)
content engine.

This is not meant to be deployed on its own. Fork it, add your domain content under
`public/domains/`, and customize `src/config.js`, `CLAUDE.md`, and branding as needed.
See `CLAUDE.md` for the architecture and the extension points a derived app can hook
into without forking core files.

---

## Sites built from this template

| Book title | github.io URL | GitHub URL |
|---|---|---|
| Algorithms 算法 | https://digital-duck.github.io/cb-algorithms/ | https://github.com/digital-duck/cb-algorithms |
| Biology 生物学 | https://digital-duck.github.io/cb_biology/ | https://github.com/digital-duck/cb_biology |
| Calculus 微积分 | https://digital-duck.github.io/cb-calculus/ | https://github.com/digital-duck/cb-calculus |
| Chemistry 化学| https://digital-duck.github.io/cb-chemistry/ | https://github.com/digital-duck/cb-chemistry |
| College Physics 物理 | https://digital-duck.github.io/cb-college-physics/ | https://github.com/digital-duck/cb-college-physics |
| Data Science 数据学| https://digital-duck.github.io/cb-data-science/ | https://github.com/digital-duck/cb-data-science |
| Data Structures 数据结构 | https://digital-duck.github.io/cb-data-structure/ | https://github.com/digital-duck/cb-data-structure |
| Graph Theory 图论 | https://digital-duck.github.io/cb-graph-intro/ | https://github.com/digital-duck/cb-graph-intro |
| Graph Theory 图论| https://digital-duck.github.io/cb-graph-network/ | https://github.com/digital-duck/cb-graph-network |
| 精气神 Jing-Qi-Shen | https://digital-duck.github.io/cb-jinqishen/ | https://github.com/digital-duck/cb-jinqishen |
| Linear Algebra 线性代数 | https://digital-duck.github.io/cb-linalg/ | https://github.com/digital-duck/cb-linalg |
| Meta-Health 元健康 | https://digital-duck.github.io/cb-meta-health/ | https://github.com/digital-duck/cb-meta-health |
| Statistics 统计学 | https://digital-duck.github.io/cb-statistics/ | https://github.com/digital-duck/cb-statistics |
| World Powers 世界强国史 | https://digital-duck.github.io/cb-world-powers/ | https://github.com/digital-duck/cb-world-powers |
| 字网 Zinets | https://digital-duck.github.io/cb-zinets/ | https://github.com/digital-duck/cb-zinets |

The phone layout, offline reading and proofreading notes are in this template. They reach a site by porting this template's commit into it; see the `port-cb-mobile` change in the graph-store `concept-book-base` store.

---

## Quick start

### 1. Frontend only (read-only — no book generation)

```bash
npm install
npm run dev
```

### 2. Full stack (frontend + book generation)

**Terminal 1 — backend** (requires the `spl123` conda env from SPL.py):

```bash
conda activate spl123
pip install -r requirements-api.txt
bash scripts/start-api.sh
```

**Terminal 2 — frontend:**

```bash
npm install
npm run dev
```

Vite proxies `/api` to the backend automatically in dev mode (see `vite.config.js`).

---

## Adding a new domain

1. Add the domain's directory under `public/domains/{id}/` with `input/graph.yaml`
   (see the graph schema in `CLAUDE.md`).
2. Add the domain's default level to `LEVEL_MAP` in `scripts/sync_from_spl.sh`.
3. Add an entry to `public/domains/catalog.json`.
4. Run `bash scripts/sync_from_spl.sh` to generate `output/graph.html` and pull any
   graph updates from SPL.py.

---

## Deployment (GitHub Pages)

```bash
npm run deploy      # vite build && gh-pages -d dist --no-history --dotfiles
```

The backend API is a local tool and is not deployed; static graph navigators and any
pre-generated concept books are baked into the build.
