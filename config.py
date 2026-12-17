import os

from dotenv import load_dotenv

load_dotenv()

HOST = os.getenv("HOST")
PORT = int(os.getenv("PORT"))
BLENDER_HOST = os.getenv("BLENDER_HOST")
BLENDER_PORT = int(os.getenv("BLENDER_PORT"))
DT = float(os.getenv("DT"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, os.getenv("CSV_FILE"))