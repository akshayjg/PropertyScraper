"""MagicBricks adapter."""
NAME = "magicbricks"
LABEL = "MagicBricks"
BASE_URL = "https://www.magicbricks.com"
SUPPORTS = {"buy": ("flat", "builder_floor", "house_villa", "plot"),
            "rent": ("flat", "builder_floor", "house_villa", "pg_room")}
