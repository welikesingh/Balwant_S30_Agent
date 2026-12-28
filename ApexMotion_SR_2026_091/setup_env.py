"""Create local developer tokens inside .env; never print them or overwrite an existing file."""
from pathlib import Path
import secrets

path = Path(".env")
template = Path(".env.example").read_text()
try:
    with path.open("x", encoding="utf-8") as f:
        f.write(template.replace("ANALYST_TOKEN=\n","ANALYST_TOKEN="+secrets.token_urlsafe(32)+"\n")
                .replace("REVIEWER_TOKEN=\n","REVIEWER_TOKEN="+secrets.token_urlsafe(32)+"\n"))
    print("Created .env. Edit EURI_API_KEY privately if using live mode.")
except FileExistsError:
    print(".env already exists; left unchanged.")
