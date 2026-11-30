"""Demo catalog: several product types (the shoe demo is just one example).

All brands are fictional. Prices are chosen so the demo script works:
Tempo 3 $139.99 -> $156.88 total (inside a $160 mandate);
Vapor Carbon $149.99 -> $167.51 total (sticker under $160, total over it).
"""

from shopping_agent.domain.models import Product, Variant

SHOE_SIZES = ("9", "9.5", "10", "10.5", "11", "11.5", "12")
APPAREL_SIZES = ("S", "M", "L", "XL")
DEFAULT_STOCK = 5

# (product_id, size, width) combos that are sold out, to exercise out-of-stock handling.
SOLD_OUT = frozenset({("stride-tempo-3", "11", "wide")})


def _sku(product_id: str, *parts: str | None) -> str:
    return "-".join([product_id, *[p for p in parts if p]])


def _shoe_variants(product_id: str, price_cents: int, widths: tuple[str, ...], colors: tuple[str, ...]) -> tuple[Variant, ...]:
    return tuple(
        Variant(
            sku=_sku(product_id, size, width, color),
            product_id=product_id,
            size=size,
            width=width,
            color=color,
            price_cents=price_cents,
            stock=0 if (product_id, size, width) in SOLD_OUT else DEFAULT_STOCK,
        )
        for size in SHOE_SIZES
        for width in widths
        for color in colors
    )


def _sized_variants(product_id: str, price_cents: int, sizes: tuple[str, ...], colors: tuple[str, ...]) -> tuple[Variant, ...]:
    return tuple(
        Variant(sku=_sku(product_id, size, None, color), product_id=product_id, size=size,
                width=None, color=color, price_cents=price_cents, stock=DEFAULT_STOCK)
        for size in sizes
        for color in colors
    )


def _color_variants(product_id: str, price_cents: int, colors: tuple[str, ...]) -> tuple[Variant, ...]:
    return tuple(
        Variant(sku=_sku(product_id, color), product_id=product_id, color=color,
                price_cents=price_cents, stock=DEFAULT_STOCK)
        for color in colors
    )


def _shoe(pid: str, name: str, brand: str, desc: str, attrs: dict[str, str]) -> Product:
    return Product(id=pid, name=name, brand=brand, category="running_shoes", description=desc, attributes=attrs)


BOTH = ("standard", "wide")
STANDARD = ("standard",)

CATALOG: tuple[tuple[Product, tuple[Variant, ...]], ...] = (
    (
        _shoe("stride-tempo-3", "Stride Labs Tempo 3", "Stride Labs",
              "Cushioned daily trainer for high weekly mileage and half/full marathon training.",
              {"surface": "road", "type": "daily_trainer", "cushion": "high", "drop_mm": "8"}),
        _shoe_variants("stride-tempo-3", 13_999, BOTH, ("blue", "black")),
    ),
    (
        _shoe("stride-vapor-carbon", "Stride Labs Vapor Carbon", "Stride Labs",
              "Carbon-plated race-day shoe. Fast and light; not meant for daily mileage.",
              {"surface": "road", "type": "racer", "cushion": "medium", "drop_mm": "6"}),
        _shoe_variants("stride-vapor-carbon", 14_999, BOTH, ("orange",)),
    ),
    (
        _shoe("pacefield-glide-max", "Pacefield Glide Max", "Pacefield",
              "Max-cushion recovery and long-run shoe.",
              {"surface": "road", "type": "max_cushion", "cushion": "max", "drop_mm": "5"}),
        _shoe_variants("pacefield-glide-max", 17_999, BOTH, ("white",)),
    ),
    (
        _shoe("pacefield-everyday", "Pacefield Everyday", "Pacefield",
              "Budget neutral trainer for easy runs.",
              {"surface": "road", "type": "daily_trainer", "cushion": "medium", "drop_mm": "10"}),
        _shoe_variants("pacefield-everyday", 9_999, STANDARD, ("grey",)),
    ),
    (
        _shoe("northline-steady", "Northline Steady", "Northline",
              "Stability trainer for runners who overpronate.",
              {"surface": "road", "type": "stability", "cushion": "high", "drop_mm": "10"}),
        _shoe_variants("northline-steady", 13_499, STANDARD, ("navy",)),
    ),
    (
        _shoe("northline-ridge-runner", "Northline Ridge Runner", "Northline",
              "Trail shoe with 5mm lugs and a rock plate for technical terrain.",
              {"surface": "trail", "type": "trail", "cushion": "medium", "drop_mm": "6"}),
        _shoe_variants("northline-ridge-runner", 12_999, BOTH, ("green",)),
    ),
    (
        Product(id="stride-cushion-socks", name="Stride Labs Cushion Socks (3-pack)", brand="Stride Labs",
                category="running_accessories", description="Cushioned running socks.", attributes={}),
        _sized_variants("stride-cushion-socks", 1_899, ("M", "L"), ("white",)),
    ),
    (
        Product(id="aerolite-rain-shell", name="Aerolite Rain Shell", brand="Aerolite", category="rain_jackets",
                description="Waterproof, breathable running jacket.", attributes={"waterproof": "yes"}),
        _sized_variants("aerolite-rain-shell", 11_999, APPAREL_SIZES, ("black", "yellow")),
    ),
    (
        Product(id="harbor-packable-jacket", name="Harbor Packable Jacket", brand="Harbor", category="rain_jackets",
                description="Light water-resistant jacket that packs into its pocket.", attributes={"waterproof": "no"}),
        _sized_variants("harbor-packable-jacket", 6_999, APPAREL_SIZES, ("red",)),
    ),
    (
        Product(id="quietwave-anc-300", name="QuietWave ANC 300", brand="QuietWave", category="headphones",
                description="Over-ear noise-cancelling headphones.", attributes={"type": "over_ear"}),
        _color_variants("quietwave-anc-300", 19_999, ("black", "silver")),
    ),
    (
        Product(id="pulse-sport-buds", name="Pulse Sport Buds", brand="Pulse", category="headphones",
                description="Sweat-resistant earbuds for running.", attributes={"type": "earbuds"}),
        _color_variants("pulse-sport-buds", 7_999, ("black",)),
    ),
)
