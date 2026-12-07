content = open('app/services/trading_engine.py', encoding='utf-8').read()
old = '        db.execute(text(""SELECT id FROM portfolios WHERE user_id = :uid FOR UPDATE""), {""uid"": user_id})'
new = '        # Row-level lock on MySQL only; SQLite used in tests does not support FOR UPDATE\n        try:\n            _dialect = db.get_bind().dialect.name\n        except Exception:\n            _dialect = ""sqlite""\n        if _dialect == ""mysql"":\n            db.execute(text(""SELECT id FROM portfolios WHERE user_id = :uid FOR UPDATE""), {""uid"": user_id})'
result = content.replace(old, new)
open('app/services/trading_engine.py', 'w', encoding='utf-8').write(result)
print('done', 'replaced' if old not in result else 'NOT replaced')