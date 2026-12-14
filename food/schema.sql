-- Source of truth for the /food page. `food.py export` turns it into the JSON the site loads.

CREATE TABLE restaurants (
  id        INTEGER PRIMARY KEY,
  name      TEXT,              -- NULL when only a map pin is known
  url       TEXT,              -- website, social page or Google Maps link
  url_dead  INTEGER NOT NULL DEFAULT 0, -- 1 = link no longer works, so the site hides it
  city      TEXT,
  country   TEXT,              -- ISO 3166-1 alpha-2
  lat       REAL,
  lng       REAL,
  checked  INTEGER NOT NULL DEFAULT 0  -- 1 = reviewed, so not listed again even if something is missing
);

CREATE TABLE dishes (
  id             INTEGER PRIMARY KEY,
  name           TEXT NOT NULL,  -- original name in the western alphabet (romanised if needed), the card title
  eaten_on       TEXT NOT NULL,  -- YYYY-MM-DD, approximate (the site shows month and year)
  photo          TEXT NOT NULL,  -- file name in src/assets/food/{full,thumb}/
  restaurant_id  INTEGER REFERENCES restaurants(id),
  recipe_url     TEXT,           -- for homemade dishes
  wordpress_slug TEXT,           -- origin on the old blog
  blog_text      TEXT            -- what the old blog said: title on the first line, then the text
);

-- A photo can show several dishes, so the names live in their own table.
CREATE TABLE dish_items (
  dish_id   INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  position  INTEGER NOT NULL,
  name      TEXT,              -- like dishes.name, only when the photo shows several dishes
  original  TEXT,              -- name in its own script, NULL when that is the western alphabet
  meaning   TEXT,              -- translation or description in English
  unchecked TEXT,              -- fields written by Claude and not reviewed yet, e.g. 'title,original'
  PRIMARY KEY (dish_id, position)
);

CREATE TABLE cuisines (
  id   INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  flag TEXT                    -- emoji, NULL for regions such as "Middle East"
);

CREATE TABLE dish_cuisines (
  dish_id    INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  cuisine_id INTEGER NOT NULL REFERENCES cuisines(id),
  PRIMARY KEY (dish_id, cuisine_id)
);

CREATE TABLE dish_tags (       -- free-form: 'homemade', 'not my photo', ...
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  tag     TEXT NOT NULL,
  PRIMARY KEY (dish_id, tag)
);
