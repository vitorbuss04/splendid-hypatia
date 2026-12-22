from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.config import DATABASE_URL, DB_SCHEMA

execution_options = {}
connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
else:
    execution_options["schema_translate_map"] = {None: DB_SCHEMA}
    connect_args["options"] = f"-c search_path={DB_SCHEMA}"

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    execution_options=execution_options,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

metadata = MetaData(schema=DB_SCHEMA) if (DB_SCHEMA and not DATABASE_URL.startswith("sqlite")) else MetaData()
Base = declarative_base(metadata=metadata)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from backend import models  # Ensure all models are registered with Base
    from sqlalchemy import inspect, text
    Base.metadata.create_all(bind=engine)

    # Safe column migrations
    try:
        schema_arg = DB_SCHEMA or None
        inspector = inspect(engine)
        tables = inspector.get_table_names(schema=schema_arg)
        with engine.connect() as conn:
            prefix = f'"{DB_SCHEMA}".' if DB_SCHEMA else ""
            if "users" in tables:
                user_cols = [c["name"] for c in inspector.get_columns("users", schema=schema_arg)]
                if "default_payment_terms" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN default_payment_terms VARCHAR(500)"))
                if "default_warranty_terms" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN default_warranty_terms VARCHAR(500)"))
                if "theme_mode" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN theme_mode VARCHAR(20) DEFAULT 'system'"))
                if "theme_seed_color" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN theme_seed_color VARCHAR(20) DEFAULT '#2563EB'"))
                if "profile_photo" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN profile_photo TEXT"))
                if "pdf_show_item_prices" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN pdf_show_item_prices BOOLEAN DEFAULT FALSE"))
                if "pdf_show_material" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN pdf_show_material BOOLEAN DEFAULT FALSE"))
                if "pdf_show_print_time" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN pdf_show_print_time BOOLEAN DEFAULT FALSE"))
                if "pdf_bom_display" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN pdf_bom_display VARCHAR(20) DEFAULT 'hidden'"))
                if "pdf_labor_display" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN pdf_labor_display VARCHAR(20) DEFAULT 'hidden'"))
                if "gemini_api_key" not in user_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}users ADD COLUMN gemini_api_key VARCHAR(500)"))
                conn.execute(text(f"UPDATE {prefix}users SET default_payment_terms = 'A combinar / 50% na aprovação e 50% na entrega.' WHERE default_payment_terms IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET default_warranty_terms = 'Garantia de fabricação contra defeitos dimensionais ou delaminação de camadas conforme especificações acordadas.' WHERE default_warranty_terms IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET theme_mode = 'system' WHERE theme_mode IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET theme_seed_color = '#2563EB' WHERE theme_seed_color IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET pdf_show_item_prices = FALSE WHERE pdf_show_item_prices IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET pdf_show_material = FALSE WHERE pdf_show_material IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET pdf_show_print_time = FALSE WHERE pdf_show_print_time IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET pdf_bom_display = 'hidden' WHERE pdf_bom_display IS NULL"))
                conn.execute(text(f"UPDATE {prefix}users SET pdf_labor_display = 'hidden' WHERE pdf_labor_display IS NULL"))
            if "filaments" in tables:
                fil_cols = [c["name"] for c in inspector.get_columns("filaments", schema=schema_arg)]
                if "color_hex" not in fil_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}filaments ADD COLUMN color_hex VARCHAR(20) DEFAULT '#10b981'"))
            if "projects" in tables:
                proj_cols = [c["name"] for c in inspector.get_columns("projects", schema=schema_arg)]
                if "delivery_days" not in proj_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}projects ADD COLUMN delivery_days INTEGER DEFAULT 3"))
                if "payment_terms" not in proj_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}projects ADD COLUMN payment_terms VARCHAR(500)"))
                if "warranty_terms" not in proj_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}projects ADD COLUMN warranty_terms VARCHAR(500)"))
                if "pricing_mode" not in proj_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}projects ADD COLUMN pricing_mode VARCHAR(20) DEFAULT 'margin'"))
                if "fixed_selling_price" not in proj_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}projects ADD COLUMN fixed_selling_price FLOAT"))
                conn.execute(text(f"UPDATE {prefix}projects SET pricing_mode = 'margin' WHERE pricing_mode IS NULL"))
            if "plates" in tables:
                plate_cols = [c["name"] for c in inspector.get_columns("plates", schema=schema_arg)]
                if "slicer_filament_profile" not in plate_cols:
                    conn.execute(text(f"ALTER TABLE {prefix}plates ADD COLUMN slicer_filament_profile VARCHAR(255)"))
            conn.commit()
    except Exception as e:
        pass
