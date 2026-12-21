import os

import psycopg2


def get_connection():
    try:
        conn = psycopg2.connect(
            host=os.getenv("PGHOST", "localhost"),
            dbname=os.getenv("PGDATABASE", "hotel_panorama"),
            user=os.getenv("PGUSER", "postgres"),
            password=os.getenv("PGPASSWORD", "12345"),
        )
        return conn
    except Exception as e:
        print("Ошибка подключения к базе данных:", e)
        return None
