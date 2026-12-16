import ast
from pathlib import Path


LIFESPAN = '''@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")
    pool = await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=5,
        timeout=5,
        command_timeout=5,
    )
    try:
        async with pool.acquire(timeout=5) as connection:
            await connection.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id BIGSERIAL PRIMARY KEY,
                    owner TEXT NOT NULL,
                    text TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        app.state.db_pool = pool
        yield
    finally:
        await pool.close()


app = FastAPI(title="Personal Assistant", lifespan=lifespan)
'''

HEALTH = '''@app.get("/health")
async def health():
    try:
        async with app.state.db_pool.acquire(timeout=5) as connection:
            await connection.fetchval("SELECT 1")
    except (asyncpg.PostgresError, OSError, TimeoutError) as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "healthy", "owner": OWNER, "database": "connected"}
'''

CREATE_NOTE = '''@app.post("/notes")
async def create_note(note: Note):
    async with app.state.db_pool.acquire(timeout=5) as connection:
        async with connection.transaction():
            note_id = await connection.fetchval(
                "INSERT INTO notes (owner, text) VALUES ($1, $2) RETURNING id",
                OWNER,
                note.text,
            )
            total = await connection.fetchval(
                "SELECT COUNT(*) FROM notes WHERE owner = $1", OWNER
            )
    return {"status": "saved", "note_id": note_id, "total": total}
'''

LIST_NOTES = '''@app.get("/notes")
async def list_notes():
    async with app.state.db_pool.acquire(timeout=5) as connection:
        rows = await connection.fetch(
            "SELECT text FROM notes WHERE owner = $1 ORDER BY id", OWNER
        )
    texts = [row["text"] for row in rows]
    return {"notes": texts, "count": len(texts)}
'''


def upgrade(source):
    tree = ast.parse(source)
    if any(isinstance(n, ast.AsyncFunctionDef) and n.name == "lifespan" for n in tree.body):
        raise ValueError("lifespan already exists; no files were changed")
    imports_os = any(
        isinstance(n, ast.Import) and any(a.name == "os" for a in n.names)
        for n in tree.body
    )
    if not imports_os:
        raise ValueError("Expected import os was not found")
    app_nodes = [
        n for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "app" for t in n.targets)
    ]
    notes_nodes = [
        n for n in tree.body
        if isinstance(n, ast.AnnAssign)
        and isinstance(n.target, ast.Name) and n.target.id == "notes"
    ]
    if len(app_nodes) != 1 or len(notes_nodes) != 1:
        raise ValueError("Expected exactly one app assignment and one notes list")
    app_node = app_nodes[0]
    if not (isinstance(app_node.value, ast.Call) and isinstance(app_node.value.func, ast.Name)
            and app_node.value.func.id == "FastAPI"):
        raise ValueError("Unexpected application initialization")
    if not (isinstance(notes_nodes[0].value, ast.List) and not notes_nodes[0].value.elts):
        raise ValueError("Expected an empty in-memory notes list")
    replacements = [(app_node, LIFESPAN), (notes_nodes[0], "")]
    for name, method, route, new_code in [
        ("health", "get", "/health", HEALTH),
        ("create_note", "post", "/notes", CREATE_NOTE),
        ("list_notes", "get", "/notes", LIST_NOTES),
    ]:
        nodes = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == name]
        if len(nodes) != 1:
            raise ValueError(f"Expected exactly one async function {name}")
        node = nodes[0]
        if len(node.decorator_list) != 1:
            raise ValueError(f"Unexpected decorators on {name}")
        dec = node.decorator_list[0]
        valid = (
            isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
            and isinstance(dec.func.value, ast.Name) and dec.func.value.id == "app"
            and dec.func.attr == method and len(dec.args) == 1
            and isinstance(dec.args[0], ast.Constant) and dec.args[0].value == route
            and not dec.keywords
        )
        if not valid:
            raise ValueError(f"Unexpected route configuration for {name}")
        replacements.append((node, new_code))
    lines = source.splitlines(keepends=True)
    edits = []
    for node, new_code in replacements:
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])]) - 1
        edits.append((start, node.end_lineno, new_code))
    for start, end, new_code in sorted(edits, reverse=True):
        lines[start:end] = [new_code]
    result = (
        "from contextlib import asynccontextmanager\n"
        "import asyncpg\n"
        "from fastapi import HTTPException\n\n" + "".join(lines)
    )
    compile(result, "app/main.py", "exec")
    return result


def main():
    path = Path("app/main.py")
    if not path.is_file() or not Path("requirements.txt").is_file() or not Path("Dockerfile").is_file():
        raise SystemExit("Run this script from solutions/assist-py")
    original = path.read_text(encoding="utf-8-sig")
    try:
        updated = upgrade(original)
    except (ValueError, SyntaxError) as error:
        raise SystemExit(f"Stopped without changing files: {error}") from error
    temporary = path.with_suffix(".py.tmp")
    temporary.write_text(updated, encoding="utf-8")
    temporary.replace(path)
    print("Updated app/main.py: PostgreSQL notes, connection pool and database health check")
    print("Other routes were preserved; build and runtime checks are still required")


if __name__ == "__main__":
    main()
