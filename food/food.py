#!/usr/bin/env python3
"""Manage the food database (food.db) behind the /food page.

  food.py export   write src/app/food/dishes.json, which the site loads
  food.py review   open a local page to check names and fill in restaurants and locations
  food.py add PHOTO --name NAME --cuisine Japan [--original X] [--meaning Y] [--date YYYY-MM-DD]
                    [--restaurant NAME] [--url URL] [--city C] [--country JP] [--tag homemade]

Needs Python 3.9+; `add` also needs ImageMagick.
"""
import argparse
import datetime
import json
import re
import sqlite3
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "src/assets/food"
OUT = HERE.parent / "src/app/food/dishes.json"
PLACE = ["restaurant", "url", "city", "country", "lat", "lng"]


def connect():
    db = sqlite3.connect(HERE / "food.db")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def compact(row):
    return {k: v for k, v in dict(row).items() if v is not None}


def export(db, quiet=False):
    cuisines = [compact(r) for r in db.execute("SELECT id, name, flag FROM cuisines ORDER BY name")]
    restaurants = [compact(r) for r in db.execute(
        "SELECT id, name, CASE WHEN url_dead THEN NULL ELSE url END AS url, city, country, lat, lng"
        " FROM restaurants WHERE id IN (SELECT restaurant_id FROM dishes) ORDER BY id")]
    dishes = []
    for d in db.execute("SELECT id, name, eaten_on AS date, photo, restaurant_id AS restaurant,"
                        " recipe_url AS recipe FROM dishes ORDER BY eaten_on DESC, id DESC").fetchall():
        dish = compact(d)
        dish["cuisines"] = [r[0] for r in db.execute(
            "SELECT cuisine_id FROM dish_cuisines WHERE dish_id = ? ORDER BY rowid", (d["id"],))]
        dish["tags"] = [r[0] for r in db.execute(
            "SELECT tag FROM dish_tags WHERE dish_id = ? ORDER BY tag", (d["id"],))]
        dish["items"] = [compact(r) for r in db.execute(
            "SELECT name, original, meaning FROM dish_items WHERE dish_id = ? ORDER BY position", (d["id"],))]
        dishes.append(dish)
    lines = ",\n".join(json.dumps(d, ensure_ascii=False) for d in dishes)
    OUT.write_text('{"cuisines": %s,\n"restaurants": %s,\n"dishes": [\n%s\n]}\n' % (
        json.dumps(cuisines, ensure_ascii=False), json.dumps(restaurants, ensure_ascii=False), lines))
    if not quiet:
        print(f"{len(dishes)} dishes, {len(restaurants)} restaurants -> {OUT}")


def from_maps(url):
    """(name, lat, lng) of a Google Maps link; short links are followed."""
    if "goo.gl" in url:
        with urllib.request.urlopen(url, timeout=30) as r:
            url = r.url
    url = urllib.parse.unquote_plus(url)
    pin = re.search(r"!3d(-?[\d.]+)!4d(-?[\d.]+)", url) or re.search(r"/(?:search/|@)(-?[\d.]+), ?(-?[\d.]+)", url)
    name = re.search(r"/maps/place/([^/@]+)", url)
    return name and name[1].strip(), pin and float(pin[1]), pin and float(pin[2])


def place(row):
    """Clean the restaurant columns of a row, filling name and coordinates from a Maps link."""
    p = {k: (str(row.get(k) or "").strip() or None) for k in PLACE}
    if p["url"] and re.search(r"goo\.gl|google\.[a-z.]+/maps", p["url"]) and not (p["lat"] and p["restaurant"]):
        name, lat, lng = from_maps(p["url"])
        p["restaurant"] = p["restaurant"] or name
        if not p["lat"]:
            p["lat"], p["lng"] = lat, lng
    p["lat"], p["lng"] = (float(p[k]) if p[k] else None for k in ("lat", "lng"))
    if p["country"]:
        p["country"] = p["country"].upper()
        if not re.fullmatch("[A-Z]{2}", p["country"]):
            raise ValueError("country must be a two-letter code, such as PT or JP")
    return p


def find_or_add_restaurant(db, p):
    """Reuse a restaurant with the same name (and city, when given), or add it."""
    for r in db.execute("SELECT id, name, city FROM restaurants WHERE name IS NOT NULL"):
        if r["name"].casefold() == (p["restaurant"] or "").casefold() and (
                not p["city"] or not r["city"] or p["city"].casefold() == r["city"].casefold()):
            return r["id"]
    return db.execute("INSERT INTO restaurants (name, url, city, country, lat, lng, checked) VALUES (?, ?, ?, ?, ?, ?, 1)",
                      [p[k] for k in PLACE]).lastrowid


def add(db, a):
    known = {r["name"].casefold(): r["id"] for r in db.execute("SELECT id, name FROM cuisines")}
    for c in a.cuisine:
        if c.casefold() not in known:
            sys.exit(f"unknown cuisine {c!r}: add it to the cuisines table first")
    date = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    p = place(vars(a))
    restaurant = find_or_add_restaurant(db, p) if p["restaurant"] or p["url"] else None
    dish = db.execute("INSERT INTO dishes (name, eaten_on, photo, restaurant_id) VALUES (?, ?, '', ?)",
                      (a.name, date.isoformat(), restaurant)).lastrowid
    photo = f"{dish}.webp"
    db.execute("UPDATE dishes SET photo = ? WHERE id = ?", (photo, dish))
    db.execute("INSERT INTO dish_items (dish_id, position, original, meaning) VALUES (?, 0, ?, ?)",
               (dish, a.original, a.meaning))
    db.executemany("INSERT INTO dish_cuisines VALUES (?, ?)", [(dish, known[c.casefold()]) for c in a.cuisine])
    db.executemany("INSERT INTO dish_tags VALUES (?, ?)", [(dish, t) for t in a.tag])
    for folder, size, quality in (("full", "1280x1280>", "78"), ("thumb", "480x480^>", "70")):
        subprocess.run(["magick", a.photo, "-auto-orient", "-strip", "-resize", size, "-quality", quality,
                        str(ASSETS / folder / photo)], check=True)
    db.commit()
    print(f"added dish {dish}")
    export(db)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("export")
    sub.add_parser("review")
    p = sub.add_parser("add")
    p.add_argument("photo")
    p.add_argument("--name", required=True)
    p.add_argument("--cuisine", required=True, action="append")
    p.add_argument("--tag", action="append", default=[])
    for option in ("original", "meaning", "date", "restaurant", "url", "city", "country", "lat", "lng"):
        p.add_argument(f"--{option}")
    args = parser.parse_args()
    if args.command == "review":
        import review
        review.serve()
    elif args.command == "add":
        add(connect(), args)
    else:
        export(connect())


if __name__ == "__main__":
    main()
