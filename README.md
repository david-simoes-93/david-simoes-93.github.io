# Portfolio

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 20.1.3.

## Development server

To start a local development server, run:

```bash
ng serve
```

Once the server is running, open your browser and navigate to `http://localhost:4200/`. The application will automatically reload whenever you modify any of the source files.

## Building

To build the project run:

```bash
npm run ng -- build --configuration development --base-href=.
```
This will compile your project and store the build artifacts in the `dist/` directory. On FireFox, go to `about:config` and set `security.fileuri.strict_origin_policy` to `false`.

For production, run

```bash
npm run ng -- build --configuration production --base-href=https://david-simoes.org/
```

Deployment is automatic: pushing to `david/angular` runs `.github/workflows/deploy.yml`, which builds the site and commits `dist/Portfolio/browser` to the `main` branch (served by GitHub Pages). Files on `main` that are not part of the build (`CNAME`, `chrono.html`, `privacy.html`, `img/`, `vids/`) are kept; add any new ones to the `KEEP` list in the workflow.

## Food page

`/food` is generated from a SQLite database, `food/food.db` (schema in `food/schema.sql`).

### Editing dishes

The editor is a page that runs only on your machine. It needs Python 3.9+, and ImageMagick to add photos. From the root of the repository, run:

```bash
python3 food/food.py edit
```

It opens http://localhost:8765 in the browser. Press Ctrl+C in the terminal to stop it. There you can add, edit and delete dishes and restaurants, and replace photos. Pasting a Google Maps link for a restaurant fills in its name and map pin.

Every save updates the database, the exported `src/app/food/dishes.json` and the photos. To publish the changes, commit them together:

```bash
git add food src/app/food src/assets/food
git commit -m "Update dishes"
git push
```

Dishes can also be added from the command line (`python3 food/food.py add --help`). After changing the database with another tool, run `python3 food/food.py export`.
