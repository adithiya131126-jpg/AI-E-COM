"""Create repeatable local products, customers, activity, and abandoned carts."""

import argparse
import random
from datetime import datetime, timedelta, timezone

from app.data_store import data_store

RNG = random.Random(3107)
NOW = datetime.now(timezone.utc)

PRODUCT_GROUPS = [
    ("Sneakers", "Everyday sneakers", (1899, 4999), [
        "Everyday Low-Top Sneaker", "Cushioned Running Sneaker", "High-Top Court Sneaker", "Knit Runner Sneaker", "Layered Court Sneaker",
        "Retro Low-Top Sneaker", "Lightweight Training Sneaker", "High-Top Street Sneaker", "Mesh Running Sneaker", "Classic Court Sneaker",
        "Canvas High-Top Sneaker", "Panelled Everyday Sneaker", "Lace-Up Court Sneaker", "Daily Trainer Sneaker", "Retro Runner Sneaker",
        "Platform Street Sneaker", "Cross-Panel High-Top", "Padded Low-Top Sneaker", "Everyday Mesh Runner", "Flexible Court Trainer",
    ]),
    ("Hoodies", "Fleece and sweatshirts", (1599, 3499), [
        "Heavyweight Pullover Hoodie", "Full-Zip Fleece Hoodie", "Relaxed Utility Hoodie", "Loopback Crew Sweatshirt", "Everyday Zip Hoodie",
        "Textured Pullover Hoodie", "Drop-Shoulder Fleece Hoodie", "Half-Zip Sweatshirt", "Cotton Hooded Sweatshirt", "Layered Hooded Top",
        "Rib-Cuff Crew Sweatshirt", "Panelled Zip Fleece", "Relaxed Pullover Sweatshirt", "Everyday Hooded Fleece", "Panelled Crew Sweatshirt",
        "Zip-Front Fleece Hoodie", "Heavy Crew Sweatshirt", "Side-Seam Pullover Hoodie", "Loose-Fit Track Hoodie", "Classic Crew Fleece",
    ]),
    ("T-shirts", "Jersey tops", (599, 1499), [
        "Box-Fit Cotton T-shirt", "Longline Rib-Neck T-shirt", "Heavy Cotton Pocket T-shirt", "Panelled Crew T-shirt", "Relaxed-Fit T-shirt",
        "Double-Stitch Crew T-shirt", "Graphic Print T-shirt", "Soft Cotton T-shirt", "Tape-Detail Crew T-shirt", "Everyday Basic T-shirt",
        "Drop-Shoulder Cotton T-shirt", "Geometric Print T-shirt", "Back-Panel Crew T-shirt", "Long-Sleeve Layering T-shirt", "Pocket Crew T-shirt",
        "Linework Print T-shirt", "Panelled Cotton T-shirt", "Workwear Stitch T-shirt", "Longline Crew T-shirt", "Boxy Everyday T-shirt",
    ]),
    ("Caps", "Caps and beanies", (499, 999), [
        "Six-Panel Everyday Cap", "Soft-Crown Running Cap", "Canvas Utility Cap", "Flat-Brim Cotton Cap", "Rib-Knit Beanie",
        "Curved-Peak Daily Cap", "Mesh-Back Sport Cap", "Corduroy Panel Cap", "Lightweight Trail Cap", "Stitched Brim Cap",
        "Low-Profile Cotton Cap", "Fold-Cuff Knit Beanie", "Washed Canvas Cap", "Wide-Visor Running Cap", "Five-Panel Camp Cap",
        "Recycled-Yarn Beanie", "Double-Layer Knit Cap", "Adjustable Track Cap", "Pocket-Detail Cap", "Everyday Brim Cap",
    ]),
    ("Bags", "Street and travel bags", (899, 2699), [
        "Everyday Crossbody Bag", "Roll-Top Backpack", "Canvas Shoulder Tote", "Compact Sling Bag", "Laptop Daypack",
        "Zip-Front Mini Bag", "Weekend Duffel", "Multi-Pocket Messenger Bag", "Foldable Market Tote", "Side-Strap Daypack",
        "Structured Gym Bag", "Water-Resistant Sling Bag", "Panelled Travel Pouch", "Utility Cargo Backpack", "Wide-Strap Crossbody",
        "Canvas Carryall Bag", "Two-Zip Utility Bag", "Lightweight Shoulder Bag", "Roll-Top City Pack", "Compact Waist Pack",
    ]),
]

INTEREST_GROUPS = [
    ["Sneakers", "Bags"],
    ["Hoodies", "T-shirts"],
    ["T-shirts", "Caps"],
    ["Bags", "Hoodies"],
    ["Sneakers", "Caps"],
]

CUSTOMER_NAMES = [
    "Aarav Mehta", "Ananya Iyer", "Kabir Sharma", "Diya Nair", "Vivaan Rao", "Isha Kapoor", "Arjun Menon", "Mira Shah", "Reyansh Patel", "Aditi Kulkarni",
    "Ishaan Reddy", "Saanvi Das", "Advait Joshi", "Tara Chatterjee", "Rohan Bhat", "Myra Khanna", "Kunal Verma", "Aanya Sinha", "Dev Malhotra", "Nisha Pillai",
    "Neil Fernandes", "Kavya Desai", "Vihaan Bose", "Meera Krishnan", "Yash Thakur", "Rhea Banerjee", "Samar Gupta", "Leela Hegde", "Aditya Rao", "Zoya Mirza",
    "Om Prakash", "Nandini Roy", "Dhruv Arora", "Pooja Shetty", "Manav Gill", "Saira Ali", "Harsh Venkatesh", "Ira Mukherjee", "Aman Chawla", "Tanvi Ghosh",
    "Ritvik Anand", "Suhana Jain", "Kartik Bansal", "Anvi Suresh", "Parth Saxena", "Avni Dutta", "Siddharth Paul", "Aisha Khan", "Mohan Iqbal", "Kriti Narang",
]

CITIES = ["Mumbai", "Bengaluru", "Delhi", "Pune", "Chennai", "Hyderabad", "Kolkata", "Ahmedabad", "Jaipur", "Kochi"]


def make_products() -> list[dict]:
    products = []
    for group_index, (category, subcategory, price_range, names) in enumerate(PRODUCT_GROUPS):
        for item_index, name in enumerate(names):
            price = RNG.randint(price_range[0], price_range[1])
            products.append({
                "id": f"p{group_index * 20 + item_index + 1:03d}",
                "name": name,
                "category": category,
                "subcategory": subcategory,
                "price": price,
                "description": f"Fictional STREETLANE demo {name.lower()} made for everyday rotation.",
                "tags": [category.casefold(), subcategory.casefold()],
                "image_url": f"/images/products/p{group_index * 20 + item_index + 1:03d}.jpg",
                "tone": ["grey", "black", "white", "red", "grey"][group_index],
                "stock": RNG.randint(8, 70),
            })
    return products


def make_customers() -> list[dict]:
    customers = []
    for index, name in enumerate(CUSTOMER_NAMES):
        first, last = name.casefold().split()
        interests = INTEREST_GROUPS[index // 10]
        customers.append({
            "id": f"customer-{index + 1:02d}",
            "name": name,
            "email": f"{first}.{last}@example.com",
            "city": CITIES[(index * 3) % len(CITIES)],
            "interests": interests,
            "created_at": (NOW - timedelta(days=RNG.randint(120, 700))).isoformat(),
            "is_inactive": index >= 42,
            "last_active_at": None,
        })
    return customers


def pick_product(products: list[dict], interests: list[str]) -> dict:
    weights = [7 if product["category"] in interests else 1 for product in products]
    return RNG.choices(products, weights=weights, k=1)[0]


def add_event(events: list[dict], customer_id: str, product_id: str, event_type: str, age_days: int, **fields: object) -> datetime:
    occurred_at = NOW - timedelta(days=age_days, hours=RNG.randint(0, 23), minutes=RNG.randint(0, 59))
    events.append({
        "id": f"evt-{len(events) + 1:06d}",
        "customer_id": customer_id,
        "product_id": product_id,
        "event_type": event_type,
        "timestamp": occurred_at.isoformat(),
        **fields,
    })
    return occurred_at


def make_history(customers: list[dict], products: list[dict]) -> tuple[list[dict], list[dict]]:
    events = []
    carts = []
    products_by_customer: dict[str, list[dict]] = {}

    for index, customer in enumerate(customers):
        customer_id = customer["id"]
        inactive = index >= 42
        interests = customer["interests"]
        recent_activity_age = RNG.randint(45, 100) if inactive else RNG.randint(0, 18)

        for _ in range(RNG.randint(8, 19)):
            product = pick_product(products, interests)
            age = RNG.randint(50, 190) if inactive else RNG.randint(max(1, recent_activity_age), 120)
            add_event(events, customer_id, product["id"], "view", age)
        for _ in range(RNG.randint(1, 4)):
            product = pick_product(products, interests)
            age = RNG.randint(55, 180) if inactive else RNG.randint(max(4, recent_activity_age), 100)
            add_event(events, customer_id, product["id"], "add_to_cart", age)
        purchase_count = 0 if index % 11 == 0 else RNG.randint(1, 6)
        for _ in range(purchase_count):
            product = pick_product(products, interests)
            age = RNG.randint(65, 200) if inactive else RNG.randint(max(12 if index < 10 else 7, recent_activity_age), 150)
            quantity = RNG.choices([1, 2, 3], [75, 20, 5])[0]
            order_id = f"seed-order-{len(events) + 1:06d}"
            add_event(events, customer_id, product["id"], "purchase", age, quantity=quantity, amount=product["price"] * quantity, order_id=order_id)

        if 10 <= index < 18:
            product = pick_product(products, interests)
            quantity = RNG.choices([1, 2], [85, 15])[0]
            order_id = f"seed-order-{len(events) + 1:06d}"
            add_event(events, customer_id, product["id"], "purchase", RNG.randint(1, 6), quantity=quantity, amount=product["price"] * quantity, order_id=order_id)

        if not inactive:
            product = pick_product(products, interests)
            add_event(events, customer_id, product["id"], "view", recent_activity_age)

    for index in range(10):
        customer = customers[index]
        for _ in range(2):
            product = pick_product(products, customer["interests"])
            age = RNG.randint(4, 8)
            added_at = NOW - timedelta(days=age, hours=RNG.randint(1, 22))
            add_event(events, customer["id"], product["id"], "add_to_cart", age)
            carts.append({
                "customer_id": customer["id"],
                "product_id": product["id"],
                "quantity": RNG.randint(1, 2),
                "added_at": added_at.isoformat(),
            })

    for customer in customers:
        own_events = [event for event in events if event["customer_id"] == customer["id"]]
        latest = max(own_events, key=lambda event: event["timestamp"])
        customer["last_active_at"] = latest["timestamp"]
        customer["is_inactive"] = (NOW - datetime.fromisoformat(latest["timestamp"])).days >= 30

    events.sort(key=lambda event: event["timestamp"])
    return events, carts


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the local JSON shop data.")
    parser.add_argument("--force", action="store_true", help="replace existing products, customers, events, and carts")
    args = parser.parse_args()

    collections = ["products", "customers", "events", "carts"]
    existing = [name for name in collections if data_store.read_collection(name)]
    if existing and not args.force:
        names = ", ".join(existing)
        raise SystemExit(f"Data already exists in: {names}. Use --force to replace it.")

    products = make_products()
    customers = make_customers()
    events, carts = make_history(customers, products)
    for name, rows in [("products", products), ("customers", customers), ("events", events), ("carts", carts)]:
        data_store.write_collection(name, rows)
    print(f"Seeded {len(products)} products, {len(customers)} customers, {len(events)} events, and {len(carts)} open cart items.")
    print(f"Inactive customers: {sum(customer['is_inactive'] for customer in customers)}")


if __name__ == "__main__":
    main()
