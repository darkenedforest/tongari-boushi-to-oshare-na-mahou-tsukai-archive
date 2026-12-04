# Tongari Boushi to Oshare na Mahou Tsukai — Archive

A fan-built reference site for the Japan-only NDS game *Tongari Boushi to Oshare na Mahou Tsukai* (Magician's Quest 2).


## Stack

- [Astro](https://astro.build/) with [React](https://react.dev/) islands — static-first for fast browsing, interactive components only on the routes that need them.
- GitHub Pages deployment via the workflow in `.github/workflows/deploy.yml`.

## Local development

```bash
npm install
npm run dev
```

Site builds to `dist/` via `npm run build`.

## Data layer

The extracted-assets gallery reads the original asset catalogs under `public/data/`. The 2D catalog is `original-2d.json`; its coverage and verification results are in `original-2d-coverage.json`. Every cartridge graphics member has its own source path, member index and original download. Selectable palette variants and rendered screens, sprite cells, font pages and animations have separate previews. The legacy manifest is retained for existing consumers.

The catalog is paged by category and asset kind. A preview or source download points to its byte range in an immutable, SHA-256-addressed public media pack. The browser fetches only the range it needs. The original graphics are read from a clean Japanese revision 1 ROM using the sibling DS translation tools' decoders.

To regenerate the 2D catalog, supply the original ROM and a dedicated scratch directory. The optional reference review folder enables additional comparisons against previously verified cartridge images.

```bash
python scripts/build_original_2d.py original.nds scratch/original-2d --reference-review "/path/to/Visual QA improvements" --publish
```

## License

Site code is MIT.

Game content (sprites, names, dialog) is © 2011 Konami Digital Entertainment. This is an unofficial fan archive and is not affiliated with Konami.
