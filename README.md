# marcuslab-site

Personal portfolio for Marcus Williams — showcases and links out to public
projects (YAMP, zigbrew, the pan lid rack, Podcast Manager, mDone,
ChukkaTimer, Polo club tycoon, Label Printer MCP, HA TickTick integration, PMaaS).

Static single-page site (`index.html`, no build step). Intended to be hosted
under **marcuslab.uk**.

- Design: the "bench" design language, defined in [`brand/`](brand/README.md) (tokens, logo
  files, guidelines and a visual guide at `/brand/guide.html`). The homepage is a live 3D
  workbench (three.js) with one object per project and the projects list beside it; the two zigbrew
  build logs under `projects/` use the same language. Scroll animation is
  [GSAP](https://gsap.com/) (ScrollTrigger, SplitText) with Lenis, self-hosted in `vendor/`.
  Without JavaScript, or with reduced motion, every page is a plain readable document.
- Assets: `assets/bench/` holds the homepage scene and the dosing ring's part models (STL,
  exported from the `zigbrew-scales` CAD); `assets/zigbrew/` holds the build logs' shared
  styles and scripts. `archive/` keeps earlier design explorations.
- Self-hosted: the Outfit and DM Mono fonts (`vendor/fonts/bench-fonts.css`) and three.js r160 with
  the three add-ons the pages use (`vendor/three/`), so the pages make no third-party requests
  apart from the analytics below.
- Analytics: cookieless [Umami](https://umami.is), self-hosted at
  `stats.marcuslab.uk` (repo `marco308/umami`). Every page loads its tracker
  (`/m.js`) in `<head>`; the pages with outbound links also load `links.js`,
  which records clicks off-site as `outbound-link` events (URL, host, and the
  `data-project` name of the homepage row the link is in) and `mailto:` clicks as `email-click`. The tracker's
  `data-domains="marcuslab.uk"` means local previews are not counted. To keep
  your own visits out, run `localStorage.setItem('umami.disabled', 1)` in the
  console on marcuslab.uk.
- Colour: see `brand/tokens/contrast.md` for the measured contrast of every pairing.
- To publish: open a pull request. GitHub Pages serves `main`, so merging puts it live.
- Checks: every pull request runs `tools/checks/` (`.github/workflows/checks.yml`): links and files on this site,
  photo dimensions, camera metadata, click tracking, HTML validity, and each page opened in a browser. `make check`
  runs the same locally.
- To preview: `make serve` (or `python3 tools/serve.py`) and open http://localhost:8000. It is a plain static
  server that tells the browser not to cache, so edits always show. Pages use absolute paths,
  so they need a server and won't work opened as files.
