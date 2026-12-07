content = open("app/services/trading_engine.py", encoding="utf-8").read()

old_line = '        db.execute(text("SELECT id FROM portfolios WHERE user_id = :uid FOR UPDATE"), {"uid": user_id})'

new_lines = '''        # Row-level lock — MySQL only; silently skip on SQLite (used in tests)
        try:
            _dialect = db.get_bind().dialect.name
        except Exception:
            _dialect = "sqlite"
        if _dialect == "mysql":
            db.execute(text("SELECT id FROM portfolios WHERE user_id = :uid FOR UPDATE"), {"uid": user_id})'''

content = content.replace(old_line, new_lines)

if "Row-level lock" in content:
    open("app/services/trading_engine.py", "w", encoding="utf-8").write(content)
    print("Fixed FOR UPDATE")
else:
    print("ERROR: replacement not applied")