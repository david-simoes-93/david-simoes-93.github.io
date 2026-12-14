#!/usr/bin/env python3
"""Manage the food database (food.db) behind the /food page.

  food.py export   write src/app/food/dishes.json, which the site loads
  food.py edit     open a local page to add, edit and delete dishes and restaurants
  food.py add PHOTO --name NAME --cuisine Japan [--original X] [--meaning Y] [--date YYYY-MM-DD]
                    [--restaurant NAME] [--url URL] [--city C] [--country JP] [--tag homemade]

Needs Python 3.9+, and ImageMagick to add photos.
"""
import argparse
import datetime
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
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


def text(value):
    return str(value if value is not None else "").strip() or None


def link(value):
    if value and not re.match("https?://", value):
        raise ValueError(f"links must start with https://, not {value!r}")
    return value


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
    p = {k: text(row.get(k)) for k in PLACE}
    link(p["url"])
    if p["url"] and re.search(r"goo\.gl|google\.[a-z.]+/maps", p["url"]) and not (p["lat"] and p["restaurant"]):
        name, lat, lng = from_maps(p["url"])
        p["restaurant"] = p["restaurant"] or name
        if not p["lat"]:
            p["lat"], p["lng"] = lat, lng
    p["lat"], p["lng"] = (float(p[k]) if p[k] else None for k in ("lat", "lng"))
    if (p["lat"] is None) != (p["lng"] is None):
        raise ValueError("give both the latitude and the longitude, or neither")
    if p["country"]:
        p["country"] = p["country"].upper()
        if not re.fullmatch("[A-Z]{2}", p["country"]):
            raise ValueError("country must be a two-letter code, such as PT or JP")
    return p


def find_or_add_restaurant(db, p):
    """Reuse a restaurant with the same link, or the same name (and city, when given), or add it."""
    same = lambda a, b: a and b and a.casefold() == b.casefold()
    for r in db.execute("SELECT id, name, url, city FROM restaurants").fetchall():
        if (p["url"] and p["url"] == r["url"]) or (
                same(p["restaurant"], r["name"]) and (not p["city"] or not r["city"] or same(p["city"], r["city"]))):
            return r["id"]
    return db.execute("INSERT INTO restaurants (name, url, city, country, lat, lng, checked) VALUES (?, ?, ?, ?, ?, ?, 1)",
                      [p[k] for k in PLACE]).lastrowid


def save_photo(source, name):
    """Store a picture in both sizes, without its metadata (which can hold the location)."""
    with tempfile.TemporaryDirectory() as folder:
        for size, resize, quality in (("full", "1280x1280>", "78"), ("thumb", "480x480^>", "70")):
            done = subprocess.run(["magick", str(source), "-auto-orient", "-strip", "-resize", resize, "-quality", quality,
                                   f"{folder}/{size}.webp"], capture_output=True, text=True)
            if done.returncode:
                raise ValueError("this file does not look like a photo")
        for size in ("full", "thumb"):
            shutil.copyfile(f"{folder}/{size}.webp", ASSETS / size / name)


def save_dish(db, d):
    """Add a dish, or update it when `d` has an id, and return the id.

    `cuisines` holds cuisine ids, `restaurant` is an id, a new place (see PLACE) or None,
    and `photo` is the path of a new picture, optional when updating.
    """
    name, dish = text(d["name"]), d.get("id")
    if not name:
        raise ValueError("the title cannot be empty")
    if not d["cuisines"]:
        raise ValueError("choose at least one cuisine")
    if not dish and not d.get("photo"):
        raise ValueError("choose a photo")
    try:
        date = datetime.date.fromisoformat(d["date"]).isoformat()
    except ValueError:
        raise ValueError("the date must look like 2026-12-31") from None
    items = [[text(i.get(k)) for k in ("name", "original", "meaning")] for i in d["items"]]
    items = [i for i in items if any(i)]
    if len(items) == 1:
        items[0][0] = None  # the title already names it
    restaurant = d["restaurant"]
    if isinstance(restaurant, dict):
        restaurant = place(restaurant)
        if not (restaurant["restaurant"] or restaurant["url"]):
            raise ValueError("give the new restaurant a name or a link")
        restaurant = find_or_add_restaurant(db, restaurant)

    values = (name, date, restaurant, link(text(d.get("recipe"))))
    if not dish:
        dish = db.execute("INSERT INTO dishes (name, eaten_on, photo) VALUES (?, ?, '')", (name, date)).lastrowid
        db.execute("UPDATE dishes SET photo = ? WHERE id = ?", (f"{dish}.webp", dish))
    if not db.execute("UPDATE dishes SET name = ?, eaten_on = ?, restaurant_id = ?, recipe_url = ? WHERE id = ?",
                      (*values, dish)).rowcount:
        raise ValueError("this dish no longer exists")
    for table in ("dish_items", "dish_cuisines", "dish_tags"):
        db.execute(f"DELETE FROM {table} WHERE dish_id = ?", (dish,))
    db.executemany("INSERT INTO dish_items VALUES (?, ?, ?, ?, ?)", [(dish, n, *i) for n, i in enumerate(items)])
    db.executemany("INSERT INTO dish_cuisines VALUES (?, ?)", [(dish, c) for c in dict.fromkeys(d["cuisines"])])
    db.executemany("INSERT INTO dish_tags VALUES (?, ?)", [(dish, t) for t in set(d["tags"])])
    if d.get("photo"):
        save_photo(d["photo"], f"{dish}.webp")
    return dish


def add(db, a):
    known = {r["name"].casefold(): r["id"] for r in db.execute("SELECT id, name FROM cuisines")}
    for c in a.cuisine:
        if c.casefold() not in known:
            sys.exit(f"unknown cuisine {c!r}: add it in the editor first")
    dish = save_dish(db, {
        "name": a.name, "date": a.date or datetime.date.today().isoformat(), "photo": a.photo,
        "cuisines": [known[c.casefold()] for c in a.cuisine], "tags": a.tag,
        "items": [{"original": a.original, "meaning": a.meaning}],
        "restaurant": vars(a) if a.restaurant or a.url else None})
    db.commit()
    print(f"added dish {dish}")
    export(db)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("export")
    sub.add_parser("edit")
    p = sub.add_parser("add")
    p.add_argument("photo")
    p.add_argument("--name", required=True)
    p.add_argument("--cuisine", required=True, action="append")
    p.add_argument("--tag", action="append", default=[])
    for option in ("original", "meaning", "date", "restaurant", "url", "city", "country", "lat", "lng"):
        p.add_argument(f"--{option}")
    args = parser.parse_args()
    if args.command == "edit":
        import editor
        editor.serve()
    elif args.command == "add":
        try:
            add(connect(), args)
        except ValueError as e:
            sys.exit(str(e))
    else:
        export(connect())


if __name__ == "__main__":
    main()
