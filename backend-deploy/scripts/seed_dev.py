"""Development-only seed script for testing RentSafe locally with 1,050+ all-India listings."""

import random
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.models.identity import User
from app.models.property import Listing, Property, PropertyAddress
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user

TARGET_TOTAL_PROPERTIES = 1050

INDIA_LOCATIONS = [
    ("Bengaluru", "Karnataka", "560", ["Indiranagar", "Koramangala", "Whitefield", "HSR Layout", "Jayanagar", "Hebbal", "Malleshwaram"]),
    ("Mysuru", "Karnataka", "570", ["Gokulam", "Vijayanagar", "Saraswathipuram"]),
    ("Mumbai", "Maharashtra", "400", ["Bandra West", "Powai", "Lower Parel", "Andheri West", "Juhu", "Worli", "Colaba"]),
    ("Pune", "Maharashtra", "411", ["Koregaon Park", "Baner", "Viman Nagar", "Kothrud", "Hinjewadi", "Aundh"]),
    ("Nagpur", "Maharashtra", "440", ["Dharampeth", "Civil Lines", "Sitabuldi"]),
    ("New Delhi", "Delhi", "110", ["Saket", "Hauz Khas", "Vasant Kunj", "Dwarka", "Greater Kailash", "Rohini"]),
    ("Gurugram", "Haryana", "122", ["DLF Phase 4", "Cyber City", "Sohna Road", "Golf Course Road", "Sector 56"]),
    ("Noida", "Uttar Pradesh", "201", ["Sector 62", "Sector 15", "Sector 137", "Greater Noida West"]),
    ("Lucknow", "Uttar Pradesh", "226", ["Gomti Nagar", "Hazratganj", "Aliganj"]),
    ("Jaipur", "Rajasthan", "302", ["Malviya Nagar", "Vaishali Nagar", "C-Scheme", "Mansarovar"]),
    ("Hyderabad", "Telangana", "500", ["Jubilee Hills", "Gachibowli", "Banjara Hills", "Madhapur", "Kondapur"]),
    ("Visakhapatnam", "Andhra Pradesh", "530", ["MVP Colony", "Beach Road", "Madhurawada"]),
    ("Chennai", "Tamil Nadu", "600", ["Adyar", "Anna Nagar", "Velachery", "T. Nagar", "OMR Thoraipakkam"]),
    ("Coimbatore", "Tamil Nadu", "641", ["RS Puram", "Race Course", "Peelamedu"]),
    ("Kochi", "Kerala", "682", ["Kakkanad", "Edappally", "Panampilly Nagar", "Marine Drive"]),
    ("Thiruvananthapuram", "Kerala", "695", ["Kowdiar", "Kazhakootam", "Pattom"]),
    ("Kolkata", "West Bengal", "700", ["Salt Lake", "Park Street", "New Town", "Ballygunge", "Alipore"]),
    ("Bhubaneswar", "Odisha", "751", ["Patia", "Saheed Nagar", "Jayadev Vihar"]),
    ("Guwahati", "Assam", "781", ["GS Road", "Beltola", "Zoo Road"]),
    ("Patna", "Bihar", "800", ["Boring Road", "Kankarbagh", "Patliputra"]),
    ("Ahmedabad", "Gujarat", "380", ["SG Highway", "Satellite", "Prahlad Nagar", "Bodakdev"]),
    ("Surat", "Gujarat", "395", ["Vesu", "Adajan", "Piplod"]),
    ("Indore", "Madhya Pradesh", "452", ["Vijay Nagar", "Palasia", "AB Road"]),
    ("Chandigarh", "Chandigarh", "160", ["Sector 17", "Sector 35", "Sector 22"]),
    ("Panaji", "Goa", "403", ["Dona Paula", "Miramar", "Porvorim"]),
]

PROPERTY_TYPES = [
    ("apartment", [1, 2, 3, 4], (650, 2200)),
    ("independent_house", [2, 3, 4], (1200, 3000)),
    ("villa", [3, 4, 5], (2000, 4200)),
    ("studio", [1], (420, 680)),
    ("pg_coliving", [1, 2], (280, 550)),
]

FURNISHINGS = ["unfurnished", "semi_furnished", "fully_furnished"]
ADJECTIVES = ["Bright", "Spacious", "Modern", "Corner", "Lake-View", "Tree-Lined", "Premium", "Sunlit", "Quiet", "Newly Renovated"]
HIGHLIGHTS = [
    "Covered car parking, 24/7 power backup, and modular kitchen.",
    "Gated society with clubhouse, gym, and round-the-clock security.",
    "Close to metro station, IT corridor, and daily conveniences.",
    "High-speed fiber readiness, airy balcony, and piped gas connection.",
    "Family-friendly neighbourhood with park access and rainwater harvesting.",
]


def seed() -> None:
    settings = get_settings()
    if settings.APP_ENV != "development":
        raise RuntimeError("seed_dev.py may only be run in development mode.")

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        demo_accounts = [
            ("tenant@rentsafe.in", "Aarav Mehta", "tenant", "Bengaluru", "Karnataka"),
            ("landlord@rentsafe.in", "Priya Sharma", "landlord", "Bengaluru", "Karnataka"),
            ("broker@rentsafe.in", "Rohan Verma", "broker", "Mumbai", "Maharashtra"),
        ]
        for email, name, role, city, state in demo_accounts:
            if db.scalar(select(User).where(User.email == email)) is None:
                register_user(
                    db,
                    RegisterRequest(
                        email=email,
                        password="RentSafe#2026",
                        full_name=name,
                        role=role,  # type: ignore[arg-type]
                        city=city,
                        state=state,
                    ),
                )

        if db.scalar(select(User).where(User.email == "admin@rentsafe.in")) is None:
            db.add(
                User(
                    email="admin@rentsafe.in",
                    password_hash=hash_password("RentSafe#2026"),
                    role=UserRole.ADMIN.value,
                    is_active=True,
                    is_verified=True,
                )
            )
            db.commit()

        landlord = db.scalar(select(User).where(User.email == "landlord@rentsafe.in"))
        assert landlord is not None

        current_count = int(db.scalar(select(func.count()).select_from(Property)) or 0)
        needed = max(0, TARGET_TOTAL_PROPERTIES - current_count)

        if needed > 0:
            rng = random.Random(2026)
            for idx in range(current_count + 1, TARGET_TOTAL_PROPERTIES + 1):
                city, state, pin_prefix, localities = INDIA_LOCATIONS[(idx - 1) % len(INDIA_LOCATIONS)]
                locality = localities[(idx // len(INDIA_LOCATIONS)) % len(localities)]
                ptype, bhk_choices, area_range = PROPERTY_TYPES[(idx - 1) % len(PROPERTY_TYPES)]
                bhk = bhk_choices[(idx - 1) % len(bhk_choices)]
                area_sqft = rng.randrange(area_range[0], area_range[1], 20)
                furnishing = FURNISHINGS[(idx - 1) % len(FURNISHINGS)]
                adj = ADJECTIVES[(idx - 1) % len(ADJECTIVES)]
                highlight = HIGHLIGHTS[(idx - 1) % len(HIGHLIGHTS)]

                # Realistic INR rent in integer paise (₹12,000 to ₹1,15,000)
                base_rent_inr = 12000 + (bhk * 9500) + ((idx * 1700) % 28000)
                if furnishing == "fully_furnished":
                    base_rent_inr += 6000
                elif furnishing == "semi_furnished":
                    base_rent_inr += 2500
                rent_paise = base_rent_inr * 100
                deposit_paise = rent_paise * 3

                prop = Property(
                    owner_id=landlord.id,
                    title=f"{locality} {bhk}BHK {ptype.replace('_', ' ').title()} #{idx}",
                    property_type=ptype,
                    bhk=bhk,
                    area_sqft=area_sqft,
                    furnishing=furnishing,
                    verification_status="verified",
                )
                prop.address = PropertyAddress(
                    line1=f"Plot {(idx % 180) + 1}, {(idx % 24) + 1}th Cross, {locality}",
                    locality=locality,
                    city=city,
                    state=state,
                    pincode=f"{pin_prefix}{100 + (idx % 899):03d}"[:6],
                )
                db.add(prop)
                db.flush()

                db.add(
                    Listing(
                        property_id=prop.id,
                        created_by_id=landlord.id,
                        headline=f"{adj} {bhk}BHK {ptype.replace('_', ' ').title()} in {locality}, {city}",
                        description=f"{highlight} Verified listing #{idx} in {city}, {state}.",
                        monthly_rent_paise=rent_paise,
                        security_deposit_paise=deposit_paise,
                        currency="INR",
                        status="active",
                        is_featured=(idx <= 6),
                    )
                )

                if idx % 200 == 0:
                    db.commit()

            db.commit()

        final_count = int(db.scalar(select(func.count()).select_from(Property)) or 0)
        print(f"Development seed complete. Total properties in DB: {final_count}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
