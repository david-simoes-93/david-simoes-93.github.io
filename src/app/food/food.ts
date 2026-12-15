import { DatePipe } from '@angular/common';
import { Component, computed, effect, ElementRef, inject, linkedSignal, signal, viewChild } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import data from './dishes.json';

interface Cuisine {
  id: number;
  name: string;
  flag?: string;
}

interface Restaurant {
  id: number;
  name?: string;
  url?: string;
  city?: string;
  country?: string;
  lat?: number;
  lng?: number;
}

interface DishItem {
  name?: string;
  original?: string;
  meaning?: string;
}

interface Dish {
  id: number;
  name: string;
  date: string;
  photo: string;
  restaurant?: number;
  recipe?: string;
  cuisines: number[];
  tags: string[];
  items: DishItem[];
}

const PAGE_SIZE = 24; // fills rows of 2, 3 and 4 cards
const HOMEMADE = 'homemade';
const NOT_MY_PHOTO = 'not my photo';

// Generated from food/food.db by `food/food.py export`.
const { cuisines, restaurants, dishes } = data as {
  cuisines: Cuisine[];
  restaurants: Restaurant[];
  dishes: Dish[];
};

/** Lower-cases and strips accents, so "pho" finds "Phở". */
function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/gi, 'd')
    .replace(/ł/gi, 'l')
    .toLowerCase();
}

const countryNames = new Intl.DisplayNames(['en'], { type: 'region' });
const cuisineById = new Map(cuisines.map((c) => [c.id, c]));
const restaurantById = new Map(
  restaurants.map((r) => [
    r.id,
    {
      ...r,
      location: [r.city, r.country && countryNames.of(r.country)].filter(Boolean).join(', '),
      map: r.lat === undefined ? undefined : `https://www.google.com/maps/search/?api=1&query=${r.lat},${r.lng}`,
    },
  ]),
);

const cards = dishes.map((dish) => {
  const dishCuisines = dish.cuisines.map((id) => cuisineById.get(id)!);
  const restaurant = dish.restaurant === undefined ? undefined : restaurantById.get(dish.restaurant);
  return {
    ...dish,
    cuisines: dishCuisines,
    restaurant,
    homemade: dish.tags.includes(HOMEMADE),
    notMyPhoto: dish.tags.includes(NOT_MY_PHOTO),
    searchText: normalize(
      [
        dish.name,
        ...dish.items.flatMap((i) => [i.name, i.original, i.meaning]),
        ...dishCuisines.map((c) => c.name),
        restaurant?.name,
        restaurant?.location,
        ...dish.tags.filter((t) => t !== NOT_MY_PHOTO),
      ].join(' '),
    ),
  };
});

type Card = (typeof cards)[number];

@Component({
  selector: 'app-food',
  imports: [DatePipe],
  templateUrl: './food.html',
  styleUrl: './food.css',
})
export class Food {
  private readonly router = inject(Router);
  private readonly params = inject(ActivatedRoute).snapshot.queryParamMap;
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  readonly total = cards.length;
  readonly cuisines = cuisines.map((c) => ({
    ...c,
    count: cards.filter((d) => d.cuisines.some((x) => x.id === c.id)).length,
  }));

  readonly query = signal(this.params.get('q') ?? '');
  readonly cuisine = signal(this.params.get('cuisine') ?? '');
  readonly onlyMine = signal(this.params.has('mine'));
  readonly opened = signal<Card | undefined>(undefined);
  /** Whether the open photo was picked at random, which offers another pick. */
  readonly shuffling = signal(false);

  readonly visible = computed(() => {
    const words = normalize(this.query()).split(/\s+/).filter(Boolean);
    const cuisine = this.cuisine();
    const onlyMine = this.onlyMine();
    return cards.filter(
      (d) =>
        (!cuisine || d.cuisines.some((c) => c.name === cuisine)) &&
        (!onlyMine || !d.notMyPhoto) &&
        words.every((w) => d.searchText.includes(w)),
    );
  });

  readonly pageCount = computed(() => Math.max(1, Math.ceil(this.visible().length / PAGE_SIZE)));

  // Starts at the page in the URL and goes back to the first one when the filters change.
  private readonly requestedPage = linkedSignal<Card[], number>({
    source: this.visible,
    computation: (_, previous) => (previous ? 1 : Math.trunc(Number(this.params.get('page'))) || 1),
  });
  readonly page = computed(() => Math.min(Math.max(1, this.requestedPage()), this.pageCount()));
  readonly pageCards = computed(() => this.visible().slice((this.page() - 1) * PAGE_SIZE, this.page() * PAGE_SIZE));

  /** First, last and the pages around the current one; null marks a gap. */
  readonly pageLinks = computed(() => {
    const links: (number | null)[] = [];
    let last = 0;
    for (let n = 1; n <= this.pageCount(); n++) {
      if (n === 1 || n === this.pageCount() || Math.abs(n - this.page()) <= 1) {
        if (n - last > 1) links.push(null);
        links.push(n);
        last = n;
      }
    }
    return links;
  });

  constructor() {
    // Keep the filters in the URL, so a filtered view can be shared.
    effect(() => {
      this.router.navigate([], {
        queryParams: {
          q: this.query() || null,
          cuisine: this.cuisine() || null,
          mine: this.onlyMine() ? 1 : null,
          page: this.page() > 1 ? this.page() : null,
        },
        replaceUrl: true,
      });
    });
  }

  pickCuisine(name: string) {
    this.cuisine.set(name);
    window.scrollTo({ top: 0 });
  }

  goToPage(page: number) {
    this.requestedPage.set(page);
    window.scrollTo({ top: 0 });
  }

  openPhoto(card: Card) {
    this.shuffling.set(false);
    this.opened.set(card);
    this.dialog().nativeElement.showModal();
  }

  /** Opens a random dish among those the filters show, never the one already open. */
  openRandom() {
    const pool = this.visible().filter((d) => d !== this.opened() || this.visible().length === 1);
    if (!pool.length) return;
    this.shuffling.set(true);
    this.opened.set(pool[Math.floor(Math.random() * pool.length)]);
    const dialog = this.dialog().nativeElement;
    if (!dialog.open) dialog.showModal();
  }

  closePhoto() {
    this.dialog().nativeElement.close();
  }

  clear() {
    this.query.set('');
    this.cuisine.set('');
    this.onlyMine.set(false);
  }
}
