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

`/food` is generated from a SQLite database, `food/food.db` (schema in `food/schema.sql`). Edit the database with any SQLite tool or with `food/food.py`, then commit the database together with the exported `src/app/food/dishes.json` and the photos.

```bash
# Add a dish: resizes the photo (needs ImageMagick) and reads name and coordinates from the Maps link
python3 food/food.py add photo.jpg --name "Gai Tod" --original "ไก่ทอด" --meaning "Fried Chicken" \
  --cuisine Thailand --date 2026-12-01 --url https://maps.app.goo.gl/... --city Aveiro --country PT

# Regenerate dishes.json after editing the database directly
python3 food/food.py export

# Check names and fill in missing restaurants and locations on a local page, which saves to the database
python3 food/food.py review
```

In the review page, pasting a Google Maps link as a restaurant's link fills in its name and coordinates.
