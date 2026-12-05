import sqlite3, json, os
# Skip if DB already has courses
if os.path.exists('lasu.db'):
    db = sqlite3.connect('lasu.db')
    cur = db.cursor()
    try:
        count = cur.execute('SELECT COUNT(*) FROM courses').fetchone()[0]
        if count > 0:
            print(f"[SKIP] {count} courses already exist - not seeding")
            db.close()
            exit()
    except: pass
    db.close()

db = sqlite3.connect('lasu.db'); cur = db.cursor()
data = [("CSC101","Intro to Computing","100"),("CSC201","Data Structures","200"),("CSC301","OS","300"),("CSC401","SE","400"),("CSC501","Project","500"),("PGD101","Research","PGD"),("MSc101","Advanced","Masters"),("PHD101","Seminar","PHD")]
for cid,title,level in data:
    cur.execute('INSERT OR REPLACE INTO courses (id,title,description,level,theory_lecture) VALUES (?,?,?,?,?)',(cid,title,title,level,f"{title} theory"))
    cur.execute('DELETE FROM quiz_questions WHERE course_id=?',(cid,))
    cur.execute('INSERT INTO quiz_questions (course_id,question,options,ans) VALUES (?,?,?,?)',(cid,f"What is {title}?",json.dumps(["A","B","C"]),1))
db.commit(); db.close()
print("✅ Seeded 8 courses")