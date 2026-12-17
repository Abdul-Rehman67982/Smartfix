"""customer marketplace, addresses, services, and reviews

Revision ID: d4281bf031c2
Revises: c9138b2f48da
"""

from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "d4281bf031c2"
down_revision: Union[str, None] = "c9138b2f48da"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CATEGORY_ROWS = (
    ("plumbing", "Plumbing", "Water systems, pipes, and fixtures.", 10, None),
    ("electrical", "Electrical", "Wiring, lighting, and electrical fixtures.", 20, None),
    ("hvac", "Heating & cooling", "Air conditioning and heating services.", 30, None),
    ("cleaning", "Cleaning", "Home and deep-cleaning services.", 40, None),
    ("carpentry", "Carpentry", "Woodwork, repairs, and installations.", 50, None),
    ("painting", "Painting", "Interior and exterior painting.", 60, None),
    ("appliance-repair", "Appliance repair", "Repair and maintenance for home appliances.", 70, None),
    ("handyman", "Handyman", "General home repairs and assembly.", 80, None),
    ("leak-repair", "Leak repair", "Find and repair leaking pipes and fixtures.", 11, "plumbing"),
    ("drain-cleaning", "Drain cleaning", "Clear clogged sinks, drains, and pipes.", 12, "plumbing"),
    ("fixture-installation", "Fixture installation", "Install sinks, taps, showers, and toilets.", 13, "plumbing"),
    ("lighting-installation", "Lighting installation", "Install or replace indoor and outdoor lighting.", 21, "electrical"),
    ("electrical-repair", "Electrical repair", "Diagnose and repair household electrical issues.", 22, "electrical"),
    ("air-conditioning", "Air conditioning", "Install, service, and repair air conditioners.", 31, "hvac"),
    ("heating-repair", "Heating repair", "Service and repair home heating systems.", 32, "hvac"),
    ("home-cleaning", "Home cleaning", "Routine residential cleaning.", 41, "cleaning"),
    ("deep-cleaning", "Deep cleaning", "Detailed cleaning for kitchens, bathrooms, and more.", 42, "cleaning"),
    ("furniture-repair", "Furniture repair", "Repair or restore household furniture.", 51, "carpentry"),
    ("furniture-assembly", "Furniture assembly", "Assemble flat-pack and household furniture.", 81, "handyman"),
    ("general-repairs", "General repairs", "Small repairs and maintenance around the home.", 82, "handyman"),
)


def _category_id(slug: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"smartfix:service-category:{slug}")


def upgrade() -> None:
    op.add_column(
        "worker_profiles",
        sa.Column("provider_type", sa.String(length=20), server_default="individual", nullable=False),
    )
    op.add_column("worker_profiles", sa.Column("business_name", sa.String(length=200), nullable=True))
    op.add_column("worker_profiles", sa.Column("profile_image_url", sa.String(length=2048), nullable=True))
    op.add_column("worker_profiles", sa.Column("location_city", sa.String(length=120), nullable=True))
    op.add_column("worker_profiles", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("worker_profiles", sa.Column("longitude", sa.Float(), nullable=True))
    op.add_column(
        "worker_profiles",
        sa.Column("is_marketplace_listed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        "ck_worker_profiles_provider_type",
        "worker_profiles",
        "provider_type IN ('individual', 'shop')",
    )
    op.create_check_constraint(
        "ck_worker_profiles_valid_coordinates",
        "worker_profiles",
        "(latitude IS NULL AND longitude IS NULL) OR "
        "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
    )
    op.create_index(
        "ix_worker_profiles_location",
        "worker_profiles",
        ["latitude", "longitude"],
    )

    op.create_table(
        "customer_addresses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_customer_addresses_valid_coordinates",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customer_addresses_customer", "customer_addresses", ["customer_id"])
    op.create_index(
        "uq_customer_addresses_default",
        "customer_addresses",
        ["customer_id"],
        unique=True,
        postgresql_where=sa.text("is_default = true"),
        sqlite_where=sa.text("is_default = 1"),
    )

    op.create_table(
        "service_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["parent_id"], ["service_categories.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index(
        "ix_service_categories_parent_active",
        "service_categories",
        ["parent_id", "is_active"],
    )
    category_table = sa.table(
        "service_categories",
        sa.column("id", sa.Uuid()),
        sa.column("parent_id", sa.Uuid()),
        sa.column("slug", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("sort_order", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        category_table,
        [
            {
                "id": _category_id(slug),
                "parent_id": _category_id(parent_slug) if parent_slug else None,
                "slug": slug,
                "name": name,
                "description": description,
                "sort_order": sort_order,
                "is_active": True,
            }
            for slug, name, description, sort_order, parent_slug in _CATEGORY_ROWS
        ],
    )

    op.create_table(
        "worker_services",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="PKR", nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("price_minor >= 0", name="ck_worker_services_price_nonnegative"),
        sa.CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes > 0",
            name="ck_worker_services_duration_positive",
        ),
        sa.ForeignKeyConstraint(["category_id"], ["service_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["worker_id"], ["worker_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "worker_id",
            "category_id",
            "title",
            name="uq_worker_services_worker_category_title",
        ),
    )
    op.create_index(
        "ix_worker_services_category_active",
        "worker_services",
        ["category_id", "is_active"],
    )
    op.create_index(
        "ix_worker_services_worker_active",
        "worker_services",
        ["worker_id", "is_active"],
    )

    op.create_table(
        "professional_portfolio_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column("image_url", sa.String(length=2048), nullable=False),
        sa.Column("caption", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["worker_id"], ["worker_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_professional_portfolio_worker_created",
        "professional_portfolio_items",
        ["worker_id", "created_at"],
    )

    op.create_table(
        "professional_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("worker_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(length=2000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_professional_reviews_rating"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["request_id"], ["service_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["worker_id"], ["worker_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id", name="uq_professional_reviews_request"),
    )
    op.create_index(
        "ix_professional_reviews_worker_created",
        "professional_reviews",
        ["worker_id", "created_at"],
    )

    bind = op.get_bind()
    customer_profiles = sa.table(
        "customer_profiles",
        sa.column("id", sa.Uuid()),
        sa.column("address", sa.Text()),
        sa.column("city", sa.String()),
    )
    addresses = sa.table(
        "customer_addresses",
        sa.column("id", sa.Uuid()),
        sa.column("customer_id", sa.Uuid()),
        sa.column("label", sa.String()),
        sa.column("address", sa.Text()),
        sa.column("city", sa.String()),
        sa.column("is_default", sa.Boolean()),
    )
    for customer_id, address, city in bind.execute(
        sa.select(customer_profiles.c.id, customer_profiles.c.address, customer_profiles.c.city)
    ):
        bind.execute(
            addresses.insert().values(
                id=uuid.uuid4(),
                customer_id=customer_id,
                label="Home",
                address=address,
                city=city,
                is_default=True,
            )
        )


def downgrade() -> None:
    op.drop_index("ix_professional_reviews_worker_created", table_name="professional_reviews")
    op.drop_table("professional_reviews")
    op.drop_index("ix_professional_portfolio_worker_created", table_name="professional_portfolio_items")
    op.drop_table("professional_portfolio_items")
    op.drop_index("ix_worker_services_worker_active", table_name="worker_services")
    op.drop_index("ix_worker_services_category_active", table_name="worker_services")
    op.drop_table("worker_services")
    op.drop_index("ix_service_categories_parent_active", table_name="service_categories")
    op.drop_table("service_categories")
    op.drop_index("uq_customer_addresses_default", table_name="customer_addresses")
    op.drop_index("ix_customer_addresses_customer", table_name="customer_addresses")
    op.drop_table("customer_addresses")
    op.drop_index("ix_worker_profiles_location", table_name="worker_profiles")
    op.drop_constraint("ck_worker_profiles_valid_coordinates", "worker_profiles", type_="check")
    op.drop_constraint("ck_worker_profiles_provider_type", "worker_profiles", type_="check")
    op.drop_column("worker_profiles", "is_marketplace_listed")
    op.drop_column("worker_profiles", "longitude")
    op.drop_column("worker_profiles", "latitude")
    op.drop_column("worker_profiles", "location_city")
    op.drop_column("worker_profiles", "profile_image_url")
    op.drop_column("worker_profiles", "business_name")
    op.drop_column("worker_profiles", "provider_type")
