import os

from dotenv import load_dotenv

load_dotenv()
token = os.getenv("SECRET_TOKEN")

if not token:
    print("SECRET_TOKEN belum diset di .env")
else:
    print(f"SECRET_TOKEN terbaca ({len(token)} karakter): {'*' * len(token)}")