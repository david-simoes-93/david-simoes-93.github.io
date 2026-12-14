"""Local page to add, edit and delete dishes and restaurants. Started by `food.py edit`."""
import base64
import json
import re
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import food

PORT = 8765
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
LOCK = threading.Lock()  # one save at a time


def load(db):
    rows = lambda sql, *args: [dict(r) for r in db.execute(sql, args)]
    dishes = rows("SELECT id, name, eaten_on AS date, photo, restaurant_id AS restaurant, recipe_url AS recipe, blog_text"
                  " FROM dishes ORDER BY eaten_on DESC, id DESC")
    for d in dishes:
        d["items"] = rows("SELECT name, original, meaning FROM dish_items WHERE dish_id = ? ORDER BY position", d["id"])
        d["cuisines"] = [r["cuisine_id"] for r in rows(
            "SELECT cuisine_id FROM dish_cuisines WHERE dish_id = ? ORDER BY rowid", d["id"])]
        d["tags"] = [r["tag"] for r in rows("SELECT tag FROM dish_tags WHERE dish_id = ? ORDER BY tag", d["id"])]
    return {"dishes": dishes, "restaurants": rows("SELECT * FROM restaurants ORDER BY name IS NULL, name COLLATE NOCASE"),
            "cuisines": rows("SELECT * FROM cuisines ORDER BY name")}


def drop_unused_cuisines(db):
    db.execute("DELETE FROM cuisines WHERE id NOT IN (SELECT cuisine_id FROM dish_cuisines)")


def save_dish(db, d):
    for n, c in enumerate(d["cuisines"]):
        if isinstance(c, dict):  # a new one
            d["cuisines"][n] = db.execute("INSERT INTO cuisines (name, flag) VALUES (?, ?)",
                                          (food.text(c["name"]), food.text(c["flag"]))).lastrowid
    with tempfile.NamedTemporaryFile() as file:
        if d.get("photo"):
            file.write(base64.b64decode(d["photo"]))
            file.flush()
            d["photo"] = file.name
        dish = food.save_dish(db, d)
    drop_unused_cuisines(db)
    return {"id": dish}


def delete_dish(db, d):
    photo = db.execute("SELECT photo FROM dishes WHERE id = ?", (d["id"],)).fetchone()
    if not photo:
        raise ValueError("this dish no longer exists")
    db.execute("DELETE FROM dishes WHERE id = ?", (d["id"],))
    drop_unused_cuisines(db)
    return {"remove": [food.ASSETS / size / photo["photo"] for size in ("full", "thumb")]}


def save_restaurant(db, d):
    p = food.place(d)
    if not (p["restaurant"] or p["url"]):
        raise ValueError("give at least a name or a link")
    db.execute("UPDATE restaurants SET checked = 1, url_dead = ?, name = ?, url = ?, city = ?, country = ?, lat = ?, lng = ?"
               " WHERE id = ?", [bool(d["url_dead"]), *(p[k] for k in food.PLACE), d["id"]])
    return {}


def delete_restaurant(db, d):
    if db.execute("SELECT 1 FROM dishes WHERE restaurant_id = ?", (d["id"],)).fetchone():
        raise ValueError("some dishes still use this restaurant")
    db.execute("DELETE FROM restaurants WHERE id = ?", (d["id"],))
    return {}


ACTIONS = {"/dish": save_dish, "/dish/delete": delete_dish,
           "/restaurant": save_restaurant, "/restaurant/delete": delete_restaurant}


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
        photo = re.fullmatch(r"/photo/(full|thumb)/([\w-]+\.webp)(\?\d+)?", self.path)
        if self.path == "/":
            self.reply((food.HERE / "editor.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/data":
            self.reply(load(food.connect()))
        elif photo and (file := food.ASSETS / photo[1] / photo[2]).exists():
            self.reply(file.read_bytes(), "image/webp")
        else:
            self.reply({"error": "not found"}, status=404)

    def do_POST(self):
        if not self.allowed():
            return
        if self.path not in ACTIONS or self.headers.get("Content-Type") != "application/json":
            return self.reply({"error": "not found"}, status=404)
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with LOCK:
            db = food.connect()
            try:
                result = ACTIONS[self.path](db, data)
                db.commit()
                food.export(db, quiet=True)
                for file in result.pop("remove", ()):
                    file.unlink(missing_ok=True)
            except (ValueError, OSError) as e:  # bad input, or a Maps link that cannot be opened
                return self.reply({"error": str(e)}, status=400)
            finally:
                db.close()
        self.reply(result)

    def log_message(self, *args):
        pass


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Food editor: http://localhost:{PORT}  (Ctrl+C to stop)")
    webbrowser.open(f"http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
