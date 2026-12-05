import os
import sqlite3
import json
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, session, jsonify, g, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'lasu-learn-secret-key-2026'

DATABASE = 'lasu.db'
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_DOCS = {'pdf', 'doc', 'docx', 'ppt', 'pptx'}
ALLOWED_VIDEOS = {'mp4', 'webm', 'mov'}
ALLOWED_IMAGES = {'jpg', 'jpeg', 'png', 'pdf'}

# ✅ FIX 1: Added 500
LEVELS = ['100', '200', '300', '400', '500', 'PGD', 'Masters', 'PHD']

# ✅ FIX 2: ADMIN PIN SUPPLIED IN CONSOLE
# Set in PowerShell: $env:ADMIN_PIN="9999"; python app.py
# If not set, default is 1234
ADMIN_PIN = os.environ.get("ADMIN_PIN", "1234")

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute('PRAGMA foreign_keys = ON')
    cur = db.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, role TEXT NOT NULL, level TEXT,
        admin_pin TEXT, lasu_id TEXT, status TEXT DEFAULT 'active')''')
    cur.execute('''CREATE TABLE IF NOT EXISTS courses (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT,
        level TEXT NOT NULL DEFAULT '100', theory_lecture TEXT,
        lecture_file TEXT, lecture_video TEXT, lecturer_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (lecturer_id) REFERENCES users (id))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS quiz_questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, course_id TEXT NOT NULL,
        question TEXT NOT NULL, options TEXT NOT NULL, ans INTEGER NOT NULL,
        FOREIGN KEY (course_id) REFERENCES courses (id) ON DELETE CASCADE)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS quiz_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL,
        course_id TEXT NOT NULL, score INTEGER NOT NULL,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP, synced INTEGER DEFAULT 0,
        FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS downloads (
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL,
        course_id TEXT NOT NULL, course_title TEXT, file_type TEXT, file_url TEXT,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP, synced INTEGER DEFAULT 0,
        FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE)''')
    db.commit()
    db.close()

def allowed_file(filename, allowed_set):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_set

def save_upload(file, allowed_set):
    if not file or file.filename == '': return None
    if not allowed_file(file.filename, allowed_set): return None
    filename = secure_filename(file.filename)
    if not filename: return None
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    filename = f"{timestamp}_{filename}"
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    return filename

def fix_course(c):
    d = dict(c)
    d['code'] = d['id']
    d['desc'] = d.get('description') or ''
    d['description'] = d.get('description') or ''
    return d

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session: return redirect('/login')
        return f(*args, **kwargs)
    return decorated

def uploader_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session: return redirect('/login')
        if session.get('role') not in ['Lecturer', 'Admin']:
            return "Access Denied: Only Lecturers and Admins can upload", 403
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session: return redirect('/login')
        if session.get('role') != 'Admin': return "Access Denied: Admins only", 403
        return f(*args, **kwargs)
    return decorated

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username'); email = request.form.get('email')
        password = request.form.get('password'); account_type = request.form.get('account_type')
        level = request.form.get('level')
        if not username or not email or not password or not account_type:
            return render_template('register.html', error="All fields are required")
        if account_type not in ('Student', 'Lecturer', 'Admin'):
            return render_template('register.html', error="Invalid account type")
        if account_type == 'Student':
            if not level or level not in LEVELS:
                return render_template('register.html', error="Students must select a valid Level")
        else: level = None
        db = get_db()
        existing = db.execute('SELECT id FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
        if existing: return render_template('register.html', error="Username or Email already exists")
        hashed_pw = generate_password_hash(password)
        admin_pin_hashed = None; lasu_id_file = None; status = 'active'
        if account_type == 'Admin':
            admin_pin = request.form.get('admin_pin'); lasu_file = request.files.get('lasu_id')
            if not admin_pin or not lasu_file or lasu_file.filename == '':
                return render_template('register.html', error="Admin requires PIN and LASU ID Card")
            # ✅ PIN must match console PIN
            if admin_pin != ADMIN_PIN:
                return render_template('register.html', error="Invalid Admin PIN - check console")
            if not allowed_file(lasu_file.filename, ALLOWED_IMAGES):
                return render_template('register.html', error="LASU ID must be jpg, jpeg, png, or pdf")
            admin_pin_hashed = generate_password_hash(admin_pin)
            lasu_id_file = save_upload(lasu_file, ALLOWED_IMAGES)
            if not lasu_id_file: return render_template('register.html', error="Failed to save LASU ID file")
            # ✅ FIXED: was account_type / approved, now role / status
            existing_admin = db.execute("SELECT id FROM users WHERE role = 'Admin' AND status = 'active'").fetchone()
            status = 'pending' if existing_admin else 'active'
        db.execute('INSERT INTO users (username, email, password, role, level, admin_pin, lasu_id, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (username, email, hashed_pw, account_type, level, admin_pin_hashed, lasu_id_file, status))
        db.commit(); return redirect('/login')
    return render_template('register.html', levels=LEVELS)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        identifier = request.form.get('identifier'); password = request.form.get('password'); login_type = request.form.get('login_type')
        if not identifier or not password or not login_type:
            return render_template('login.html', error="All fields are required")
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ? OR email = ?', (identifier, identifier)).fetchone()
        if not user or not check_password_hash(user['password'], password):
            return render_template('login.html', error="Invalid username/email or password")
        if user['role'] != login_type:
            return render_template('login.html', error=f"This account was created as {user['role']}. You cannot login as {login_type}.")
        if user['status'] != 'active':
            return render_template('login.html', error="Your account is pending admin approval.")
        if login_type == 'Admin':
            admin_pin_entered = request.form.get('admin_pin', '')
            # ✅ Check against console PIN OR stored hash
            if admin_pin_entered != ADMIN_PIN and not (user['admin_pin'] and check_password_hash(user['admin_pin'], admin_pin_entered)):
                return render_template('login.html', error="Invalid Admin PIN")
        session['user_id'] = user['id']; session['username'] = user['username']
        session['email'] = user['email']; session['role'] = user['role']
        try: session['level'] = user['level']
        except Exception: session['level'] = None
        return redirect('/dashboard')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear(); return redirect('/login')

@app.route('/')
def index():
    if 'user_id' in session: return redirect('/dashboard')
    return redirect('/login')

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db(); role = session.get('role'); level = session.get('level')
    if role == 'Student':
        courses_list = []
        if level:
            courses = db.execute('SELECT * FROM courses WHERE level = ? ORDER BY created_at DESC', (level,)).fetchall()
            courses_list = [fix_course(c) for c in courses]
        downloaded_count = db.execute('SELECT COUNT(*) as c FROM downloads WHERE student_id = ?', (session['user_id'],)).fetchone()['c']
        quiz_count = db.execute('SELECT COUNT(*) as c FROM quiz_results WHERE student_id = ?', (session['user_id'],)).fetchone()['c']
        return render_template('dashboard.html', courses=courses_list, level=level, name=session['username'], role=role, downloaded_count=downloaded_count, quiz_count=quiz_count)
    else:
        courses = db.execute('SELECT * FROM courses ORDER BY created_at DESC').fetchall()
        courses_list = [fix_course(c) for c in courses]
        total_students = db.execute("SELECT COUNT(*) as c FROM users WHERE role = 'Student'").fetchone()['c']
        total_downloads = db.execute('SELECT COUNT(*) as c FROM downloads').fetchone()['c']
        return render_template('dashboard.html', courses=courses_list, total_students=total_students, total_downloads=total_downloads, name=session['username'], role=role)

@app.route('/view/<course_id>')
@login_required
def view_file(course_id):
    db = get_db()
    course = db.execute('SELECT * FROM courses WHERE id = ?', (course_id,)).fetchone()
    if not course: return "Course not found", 404
    course_dict = fix_course(course)
    if session.get('role') == 'Student':
        if course_dict.get('level') != session.get('level'):
            return "Access Denied: This course is not for your level", 403
    file_url = None; file_type = None; file_name = course_dict.get('lecture_file')
    if file_name:
        file_url = '/static/uploads/' + file_name
        file_type = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
    video_url = None; video_name = course_dict.get('lecture_video')
    if video_name: video_url = '/static/uploads/' + video_name
    doc_text = None
    if file_type in ['doc', 'docx', 'ppt', 'pptx']:
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file_name)
        if os.path.exists(filepath) and file_type == 'docx':
            try:
                import docx; doc = docx.Document(filepath)
                doc_text = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
            except Exception: doc_text = None
    return render_template('view.html', course=course_dict, file_url=file_url, file_type=file_type, video_url=video_url, doc_text=doc_text)

@app.route('/course/<course_id>')
@login_required
def course_page(course_id):
    db = get_db()
    course = db.execute('SELECT * FROM courses WHERE id = ?', (course_id,)).fetchone()
    if not course: return "Course not found", 404
    course_dict = fix_course(course)
    if session.get('role') == 'Student':
        if course_dict.get('level') != session.get('level'):
            return "Access Denied: This course is not for your level", 403
    course_dict['lessons'] = []; course_dict['quiz'] = []
    return render_template('course.html', course=course_dict)

@app.route('/quiz/<course_id>')
@login_required
def quiz_page(course_id):
    db = get_db()
    course = db.execute('SELECT * FROM courses WHERE id = ?', (course_id,)).fetchone()
    if not course: return "Course not found", 404
    if session.get('role') == 'Student' and course['level'] != session.get('level'):
        return "Access Denied: This course is not for your level", 403
    questions = db.execute('SELECT question as q, options, ans FROM quiz_questions WHERE course_id = ?', (course_id,)).fetchall()
    quiz_list = []
    for q in questions:
        try: options = json.loads(q['options'])
        except (ValueError, TypeError): options = []
        quiz_list.append({'q': q['q'], 'options': options, 'ans': q['ans']})
    if not quiz_list:
        quiz_list = [{'q': 'Sample: LASU is located in?', 'options': ['Lagos', 'Abuja', 'Kano'], 'ans': 0}, {'q': 'Sample: 2 + 2 = ?', 'options': ['3', '4', '5'], 'ans': 1}]
    course_dict = fix_course(course); course_dict['quiz'] = quiz_list; course_dict['lessons'] = []
    return render_template('quiz.html', course=course_dict)

@app.route('/progress')
@login_required
def progress_page():
    db = get_db()
    if session.get('role') == 'Student':
        progress_rows = db.execute('SELECT course_id, MAX(score) as max_score FROM quiz_results WHERE student_id = ? GROUP BY course_id', (session['user_id'],)).fetchall()
        progress = {row['course_id']: row['max_score'] for row in progress_rows}
        quizzes = db.execute('SELECT course_id as courseId, score, date, synced FROM quiz_results WHERE student_id = ? ORDER BY date DESC', (session['user_id'],)).fetchall()
        downloads = db.execute('SELECT course_title, file_type, date FROM downloads WHERE student_id = ? ORDER BY date DESC', (session['user_id'],)).fetchall()
        return render_template('progress.html', progress=progress, quizzes=[dict(q) for q in quizzes], downloads=[dict(d) for d in downloads], name=session['username'])
    else:
        all_progress = db.execute('SELECT u.username as student_name, q.course_id as courseId, q.score, q.synced, 0 as downloaded FROM quiz_results q JOIN users u ON q.student_id = u.id ORDER BY q.date DESC LIMIT 50').fetchall()
        courses = db.execute('SELECT * FROM courses').fetchall()
        all_students = db.execute("SELECT id, username, email, level FROM users WHERE role = 'Student'").fetchall()
        pending_count = db.execute('SELECT COUNT(*) as c FROM quiz_results WHERE synced = 0').fetchone()['c']
        return render_template('progress.html', all_progress=[dict(r) for r in all_progress], courses=[fix_course(c) for c in courses], all_students=[dict(s) for s in all_students], pending_count=pending_count, name=session['username'])

@app.route('/api/sync', methods=['POST'])
@login_required
def api_sync():
    data = request.get_json(silent=True) or {}; results = data.get('results', [])
    db = get_db(); count = 0
    for r in results:
        course_id = r.get('courseId'); score = r.get('score'); date = r.get('date') or datetime.now().isoformat()
        if course_id is None or score is None: continue
        db.execute('INSERT INTO quiz_results (student_id, course_id, score, date, synced) VALUES (?, ?, ?, ?, 1)', (session['user_id'], course_id, score, date)); count += 1
    db.commit(); return jsonify({'status': 'success', 'success': True, 'count': count})

@app.route('/api/sync_download', methods=['POST'])
@login_required
def api_sync_download():
    data = request.get_json(silent=True) or {}; downloads = data.get('downloads', [])
    db = get_db(); count = 0
    for d in downloads:
        course_id = d.get('courseId')
        if course_id is None: continue
        date = d.get('date') or datetime.now().isoformat()
        db.execute('INSERT INTO downloads (student_id, course_id, course_title, file_type, file_url, date, synced) VALUES (?, ?, ?, ?, ?, ?, 1)',
            (session['user_id'], course_id, d.get('courseTitle'), d.get('fileType'), d.get('fileUrl'), date)); count += 1
    db.commit(); return jsonify({'status': 'success', 'success': True, 'count': count})

@app.route('/admin', methods=['GET', 'POST'])
@admin_required
def admin_page():
    db = get_db()
    if request.method == 'POST':
        course_id = request.form.get('id'); title = request.form.get('title'); desc = request.form.get('desc'); level = request.form.get('level'); theory = request.form.get('theory_lecture')
        if not course_id or not title or not level: return "Course ID, Title and Level are required", 400
        if level not in LEVELS: return "Invalid Level", 400
        lecture_file = request.files.get('lecture_file'); lecture_video = request.files.get('lecture_video')
        saved_pdf = save_upload(lecture_file, ALLOWED_DOCS) if lecture_file else None
        saved_video = save_upload(lecture_video, ALLOWED_VIDEOS) if lecture_video else None
        try:
            db.execute('INSERT INTO courses (id, title, description, level, theory_lecture, lecture_file, lecture_video, lecturer_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (course_id, title, desc, level, theory, saved_pdf, saved_video, session['user_id'])); db.commit()
        except sqlite3.IntegrityError: return "Course ID already exists", 400
        return redirect('/admin')
    courses = db.execute('SELECT * FROM courses ORDER BY created_at DESC').fetchall()
    courses_list = []
    for c in courses:
        cdict = fix_course(c)
        lesson_count = db.execute('SELECT COUNT(*) as c FROM quiz_questions WHERE course_id = ?', (c['id'],)).fetchone()['c']
        cdict['lessons'] = [1] * lesson_count; courses_list.append(cdict)
    pending_admins = db.execute("SELECT id, username, email, lasu_id FROM users WHERE role = 'Admin' AND status = 'pending'").fetchall()
    return render_template('admin.html', courses=courses_list, pending_admins=[dict(p) for p in pending_admins], levels=LEVELS)

@app.route('/add_quiz_question/<course_id>', methods=['POST'])
@uploader_required
def add_quiz_question(course_id):
    db = get_db()
    course = db.execute('SELECT id FROM courses WHERE id = ?', (course_id,)).fetchone()
    if not course: return "Course not found", 404
    question = request.form.get('question'); options_raw = request.form.getlist('option'); ans = request.form.get('ans')
    if not question or not options_raw or ans is None: return "Question, options and answer index are required", 400
    try: ans_idx = int(ans)
    except ValueError: return "Answer index must be an integer", 400
    if ans_idx < 0 or ans_idx >= len(options_raw): return "Answer index out of range", 400
    db.execute('INSERT INTO quiz_questions (course_id, question, options, ans) VALUES (?, ?, ?, ?)', (course_id, question, json.dumps(options_raw), ans_idx))
    db.commit(); return redirect(f'/course/{course_id}')

@app.route('/upload_lecture', methods=['GET', 'POST'])
@uploader_required
def upload_lecture_new():
    db = get_db()
    if request.method == 'GET': return render_template('upload_lecture.html')
    title = request.form.get('course_title'); code = request.form.get('course_code'); level = request.form.get('level'); theory = request.form.get('theory_lecture')
    if not title or not code or not level: return "Title, Code and Level are required", 400
    if level not in LEVELS: return "Invalid Level", 400
    if db.execute('SELECT id FROM courses WHERE id = ?', (code,)).fetchone(): return "Course Code already exists", 400
    lecture_file = request.files.get('lecture_file'); lecture_video = request.files.get('lecture_video')
    saved_pdf = save_upload(lecture_file, ALLOWED_DOCS) if lecture_file else None
    saved_video = save_upload(lecture_video, ALLOWED_VIDEOS) if lecture_video else None
    db.execute('INSERT INTO courses (id, title, description, level, theory_lecture, lecture_file, lecture_video, lecturer_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, title, title, level, theory, saved_pdf, saved_video, session['user_id']))
    db.commit(); return redirect('/dashboard')

@app.route('/upload_lecture/<course_id>', methods=['POST'])
@uploader_required
def upload_lecture(course_id):
    db = get_db()
    course = db.execute('SELECT * FROM courses WHERE id = ?', (course_id,)).fetchone()
    if not course: return "Course not found", 404
    theory = request.form.get('theory_lecture'); lecture_file = request.files.get('lecture_file'); lecture_video = request.files.get('lecture_video'); level = request.form.get('level')
    saved_pdf = course['lecture_file']; saved_video = course['lecture_video']
    if lecture_file and lecture_file.filename != '':
        new_pdf = save_upload(lecture_file, ALLOWED_DOCS)
        if new_pdf: saved_pdf = new_pdf
    if lecture_video and lecture_video.filename != '':
        new_video = save_upload(lecture_video, ALLOWED_VIDEOS)
        if new_video: saved_video = new_video
    if level and level in LEVELS:
        db.execute('UPDATE courses SET level = ?, theory_lecture = ?, lecture_file = ?, lecture_video = ? WHERE id = ?', (level, theory, saved_pdf, saved_video, course_id))
    elif theory is not None:
        db.execute('UPDATE courses SET theory_lecture = ?, lecture_file = ?, lecture_video = ? WHERE id = ?', (theory, saved_pdf, saved_video, course_id))
    else:
        db.execute('UPDATE courses SET lecture_file = ?, lecture_video = ? WHERE id = ?', (saved_pdf, saved_video, course_id))
    db.commit(); return redirect(f'/course/{course_id}')

@app.route('/delete_course/<course_id>')
@uploader_required
def delete_course(course_id):
    db = get_db()
    db.execute('DELETE FROM quiz_questions WHERE course_id = ?', (course_id,))
    db.execute('DELETE FROM quiz_results WHERE course_id = ?', (course_id,))
    db.execute('DELETE FROM downloads WHERE course_id = ?', (course_id,))
    db.execute('DELETE FROM courses WHERE id = ?', (course_id,)); db.commit()
    return redirect('/admin' if session.get('role') == 'Admin' else '/dashboard')

@app.route('/approve_admin/<int:user_id>')
@admin_required
def approve_admin(user_id):
    db = get_db(); db.execute("UPDATE users SET status = 'active' WHERE id = ? AND role = 'Admin'", (user_id,)); db.commit(); return redirect('/admin')

@app.route('/reject_admin/<int:user_id>')
@admin_required
def reject_admin(user_id):
    db = get_db(); db.execute("DELETE FROM users WHERE id = ? AND role = 'Admin' AND status = 'pending'", (user_id,)); db.commit(); return redirect('/admin')

@app.route('/manifest.json')
def manifest(): return app.send_static_file('manifest.json')

@app.route('/sw.js')
def sw(): return app.send_static_file('sw.js')

if __name__ == '__main__':
    init_db()
    print("=== LASU E-Learning Offline PWA ===")
    print(f"=== ADMIN PIN: {ADMIN_PIN} ===")
    print("Share this PIN only with Admins")
    print("Run: http://127.0.0.1:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)