from sqlalchemy import select

from app.database import SessionLocal
from app.models.destination import Destination
from app.models.learning_category import LearningCategory


DESTINATIONS = [
    # 28 States
    ("Andhra Pradesh", "andhra-pradesh", "state"),
    ("Arunachal Pradesh", "arunachal-pradesh", "state"),
    ("Assam", "assam", "state"),
    ("Bihar", "bihar", "state"),
    ("Chhattisgarh", "chhattisgarh", "state"),
    ("Goa", "goa", "state"),
    ("Gujarat", "gujarat", "state"),
    ("Haryana", "haryana", "state"),
    ("Himachal Pradesh", "himachal-pradesh", "state"),
    ("Jharkhand", "jharkhand", "state"),
    ("Karnataka", "karnataka", "state"),
    ("Kerala", "kerala", "state"),
    ("Madhya Pradesh", "madhya-pradesh", "state"),
    ("Maharashtra", "maharashtra", "state"),
    ("Manipur", "manipur", "state"),
    ("Meghalaya", "meghalaya", "state"),
    ("Mizoram", "mizoram", "state"),
    ("Nagaland", "nagaland", "state"),
    ("Odisha", "odisha", "state"),
    ("Punjab", "punjab", "state"),
    ("Rajasthan", "rajasthan", "state"),
    ("Sikkim", "sikkim", "state"),
    ("Tamil Nadu", "tamil-nadu", "state"),
    ("Telangana", "telangana", "state"),
    ("Tripura", "tripura", "state"),
    ("Uttar Pradesh", "uttar-pradesh", "state"),
    ("Uttarakhand", "uttarakhand", "state"),
    ("West Bengal", "west-bengal", "state"),

    # 8 Union Territories
    ("Andaman and Nicobar Islands", "andaman-nicobar", "union_territory"),
    ("Chandigarh", "chandigarh", "union_territory"),
    (
        "Dadra and Nagar Haveli and Daman and Diu",
        "dadra-nagar-haveli-daman-diu",
        "union_territory",
    ),
    ("Delhi", "delhi", "union_territory"),
    ("Jammu and Kashmir", "jammu-kashmir", "union_territory"),
    ("Ladakh", "ladakh", "union_territory"),
    ("Lakshadweep", "lakshadweep", "union_territory"),
    ("Puducherry", "puducherry", "union_territory"),
]


PLAYABLE_DESTINATIONS = {
    "west-bengal",
    "rajasthan",
    "kerala",
}


LEARNING_CATEGORIES = [
    (
        "Geography",
        "geography",
        "Discover India's landscapes, rivers, mountains, states and regions.",
        "map",
    ),
    (
        "Dance & Music",
        "dance-music",
        "Explore regional dances, musical traditions and instruments.",
        "music",
    ),
    (
        "Food",
        "food",
        "Discover regional foods, ingredients and culinary traditions.",
        "utensils",
    ),
    (
        "Festivals",
        "festivals",
        "Learn about celebrations, traditions and festivals across India.",
        "party-popper",
    ),
    (
        "Famous Places",
        "famous-places",
        "Visit remarkable landmarks, monuments and places of interest.",
        "landmark",
    ),
    (
        "Languages",
        "languages",
        "Discover India's languages, scripts and ways of communicating.",
        "languages",
    ),
    (
        "Famous People",
        "famous-people",
        "Meet inspiring people who have shaped India's history and culture.",
        "users",
    ),
    (
        "Nature & Wildlife",
        "nature-wildlife",
        "Explore India's forests, animals, birds and natural wonders.",
        "trees",
    ),
]


def seed_catalog():
    db = SessionLocal()

    destination_created = 0
    destination_updated = 0
    category_created = 0
    category_updated = 0

    try:
        # Seed destinations
        for name, slug, destination_type in DESTINATIONS:
            destination = db.scalar(
                select(Destination).where(Destination.slug == slug)
            )

            is_playable = slug in PLAYABLE_DESTINATIONS

            if destination is None:
                destination = Destination(
                    name=name,
                    slug=slug,
                    destination_type=destination_type,
                    is_playable=is_playable,
                    is_active=True,
                )
                db.add(destination)
                destination_created += 1
            else:
                destination.name = name
                destination.destination_type = destination_type
                destination.is_playable = is_playable
                destination.is_active = True
                destination_updated += 1

        # Seed learning categories
        for name, slug, description, icon in LEARNING_CATEGORIES:
            category = db.scalar(
                select(LearningCategory).where(
                    LearningCategory.slug == slug
                )
            )

            if category is None:
                category = LearningCategory(
                    name=name,
                    slug=slug,
                    description=description,
                    icon=icon,
                )
                db.add(category)
                category_created += 1
            else:
                category.name = name
                category.description = description
                category.icon = icon
                category_updated += 1

        db.commit()

        print("\nExplore India catalogue seeded successfully!")
        print("---------------------------------------------")
        print(f"Destinations created: {destination_created}")
        print(f"Destinations updated: {destination_updated}")
        print(f"Learning categories created: {category_created}")
        print(f"Learning categories updated: {category_updated}")
        print(f"Total destinations: {len(DESTINATIONS)}")
        print(f"Playable destinations: {len(PLAYABLE_DESTINATIONS)}")
        print(f"Coming Soon destinations: {len(DESTINATIONS) - len(PLAYABLE_DESTINATIONS)}")
        print(f"Total learning categories: {len(LEARNING_CATEGORIES)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_catalog()