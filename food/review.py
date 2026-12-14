"""Local page to check dish names and fill in restaurants. Started by `food.py review`."""
import json
import re
import threading
import unicodedata
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import food

PORT = 8765
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
LOCK = threading.Lock()  # one save at a time


def before(line, item, several):
    """Split a line of the old blog, such as "たこ焼き (Takoyaki) – Octopus Balls", over the fields of a dish."""
    left, dash, meaning = line.partition(" – ")
    foreign = any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in left)
    if not foreign:
        if dash:
            return {"name": left, "meaning": meaning}
        is_name = several and item["name"] and item["name"] in line
        return {"name" if is_name else "meaning": line}
    original, _, bracket = left.partition(" (")
    if not bracket:
        return {"original": left, "meaning": meaning}
    bracket = bracket.removesuffix(")")
    if not dash and bracket.casefold() in (item["meaning"] or "").casefold():
        return {"original": original, "meaning": bracket}
    return {"original": original, "name": bracket, "meaning": meaning}


def load(db):
    """Everything that still needs a look."""
    rows = lambda sql: [dict(r) for r in db.execute(sql)]
    names = rows("SELECT id, name AS title, photo, blog_text, wordpress_slug IS NOT NULL AS old FROM dishes"
                 " WHERE id IN (SELECT dish_id FROM dish_items WHERE unchecked IS NOT NULL)")
    for d in names:
        d["items"] = [dict(r) for r in db.execute(
            "SELECT position, name, original, meaning, unchecked FROM dish_items WHERE dish_id = ? ORDER BY position",
            (d["id"],))]
        d["before"], *text = (d.pop("blog_text") or "").split("\n")
        lines = [t for t in text if not t.startswith("@")]
        for n, i in enumerate(d["items"]):
            i["before"] = before(lines[n], i, len(d["items"]) > 1) if n < len(lines) else {}
    # Riskiest first: descriptions, then names in other scripts, then titles.
    written = lambda d: ",".join(i["unchecked"] or "" for i in d["items"])
    names.sort(key=lambda d: ("meaning" not in written(d), "original" not in written(d), -d["id"]))
    restaurants = rows("SELECT * FROM restaurants r WHERE NOT checked AND (lat IS NULL OR city IS NULL OR name IS NULL)"
                       " AND id IN (SELECT restaurant_id FROM dishes) ORDER BY country, city, name")
    for r in restaurants:
        r["dishes"] = [dict(d) for d in db.execute(
            "SELECT id, name, photo, eaten_on, wordpress_slug IS NOT NULL AS old FROM dishes WHERE restaurant_id = ?",
            (r["id"],))]
    dishes = rows("SELECT id, name, photo, eaten_on, wordpress_slug IS NOT NULL AS old,"
                  " (SELECT group_concat(tag) FROM dish_tags WHERE dish_id = id) AS tags"
                  " FROM dishes WHERE restaurant_id IS NULL ORDER BY eaten_on DESC, id DESC")
    known = rows("SELECT name, city FROM restaurants WHERE name IS NOT NULL ORDER BY name")
    return {"names": names, "restaurants": restaurants, "dishes": dishes, "known": known}


def save_names(db, d):
    text = lambda v: (v or "").strip() or None
    if not text(d["title"]):
        raise ValueError("the title cannot be empty")
    db.execute("UPDATE dishes SET name = ? WHERE id = ?", (text(d["title"]), d["id"]))
    for i in d["items"]:
        db.execute("UPDATE dish_items SET name = ?, original = ?, meaning = ?, unchecked = NULL"
                   " WHERE dish_id = ? AND position = ?",
                   (text(i["name"]), text(i["original"]), text(i["meaning"]), d["id"], i["position"]))
    return {}


def save_restaurant(db, d):
    p = food.place(d)
    # A changed link is taken to be a working one.
    db.execute("UPDATE restaurants SET checked = 1, url_dead = url_dead AND url IS ?, name = ?, url = ?, city = ?,"
               " country = ?, lat = ?, lng = ? WHERE id = ?", [p["url"], *(p[k] for k in food.PLACE), d["id"]])
    return p


def save_dish_place(db, d):
    p = food.place(d)
    if not (p["restaurant"] or p["url"]):
        raise ValueError("give at least a restaurant name or a link")
    restaurant = food.find_or_add_restaurant(db, p)
    db.execute("UPDATE dishes SET restaurant_id = ? WHERE id = ?", (restaurant, d["id"]))
    return dict(db.execute("SELECT name AS restaurant, url, city, country, lat, lng FROM restaurants WHERE id = ?",
                           (restaurant,)).fetchone())


SAVE = {"/names": save_names, "/restaurant": save_restaurant, "/dish-place": save_dish_place}


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, kind="application/json", status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        """Only this page may talk to the server, not other sites open in the browser."""
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in HOSTS and (not origin or origin.removeprefix("http://") in HOSTS):
            return True
        self.reply({"error": "forbidden"}, status=403)
        return False

    def do_GET(self):
        if not self.allowed():
            return
        photo = re.fullmatch(r"/photo/(full|thumb)/([\w-]+\.webp)", self.path)
        if self.path == "/":
            self.reply((food.HERE / "review.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/data":
            self.reply(load(food.connect()))
        elif photo and (file := food.ASSETS / photo[1] / photo[2]).exists():
            self.reply(file.read_bytes(), "image/webp")
        else:
            self.reply({"error": "not found"}, status=404)

    def do_POST(self):
        if not self.allowed():
            return
        if self.path not in SAVE or self.headers.get("Content-Type") != "application/json":
            return self.reply({"error": "not found"}, status=404)
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with LOCK:
            db = food.connect()
            try:
                result = SAVE[self.path](db, data)
                db.commit()
                food.export(db, quiet=True)
            except (ValueError, OSError) as e:  # bad input, or a Maps link that cannot be opened
                return self.reply({"error": str(e)}, status=400)
            finally:
                db.close()
        self.reply(result)

    def log_message(self, *args):
        pass


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Review page: http://localhost:{PORT}  (Ctrl+C to stop)")
    webbrowser.open(f"http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
