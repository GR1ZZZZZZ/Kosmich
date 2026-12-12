import sqlite3
c = sqlite3.connect('bots/data/own_sponsors.db')
cur = c.cursor()
cur.execute("PRAGMA table_info(own_sponsors)")
cols = cur.fetchall()
print('Columns:', cols)
cur.execute("SELECT * FROM own_sponsors")
rows = cur.fetchall()
print('Rows:', rows)
for row in rows:
    print(row)
c.close()