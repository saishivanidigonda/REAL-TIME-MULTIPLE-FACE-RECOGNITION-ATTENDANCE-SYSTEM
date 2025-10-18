import streamlit as st
import mysql.connector
import bcrypt
import cv2
import face_recognition
import numpy as np
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from io import BytesIO
from PIL import Image

# ----------------- CONFIG -----------------
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "1234",
    "database": "face"
}

BRANCHES = ["CSE", "ECE", "EEE", "MECH", "CIVIL", "IT", "CSD", "IOT", "CSM", "CSW", "MBA"]

# ----------------- UTILS -----------------
def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)

def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt())

def check_password(password, hashed):
    return bcrypt.checkpw(password.encode(), hashed.encode() if isinstance(hashed, str) else hashed)

def create_face_encodings_table():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS face_encodings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            htno VARCHAR(50) NOT NULL,
            encoding LONGBLOB NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    cursor.close()
    conn.close()

def safe_face_recognition(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except Exception:
        return []

def save_student_face(htno, full_name, face_encoding):
    create_face_encodings_table()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO face_encodings (htno, encoding) VALUES (%s, %s) ON DUPLICATE KEY UPDATE encoding=%s",
        (htno, face_encoding.tobytes(), face_encoding.tobytes())
    )
    conn.commit()
    cursor.close()
    conn.close()

def load_student_face(htno):
    create_face_encodings_table()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT encoding FROM face_encodings WHERE htno=%s", (htno,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    if row:
        return np.frombuffer(row[0], dtype=np.float64)
    return None

def send_otp_email(email, otp):
    sender = "youremail@gmail.com"
    password = "yourapppassword"
    msg = MIMEMultipart()
    msg["From"] = sender
    msg["To"] = email
    msg["Subject"] = "Password Reset OTP"
    msg.attach(MIMEText(f"Your OTP is {otp}", "plain"))
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(sender, password)
        server.sendmail(sender, email, msg.as_string())

# ----------------- LOGIN -----------------
def login(email, password, role):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if role == "teacher":
        cursor.execute("SELECT empid, full_name, email, branch, photo, password_hash FROM teachers WHERE email=%s", (email,))
    else:
        cursor.execute("SELECT htno, full_name, email, branch, year, photo, password_hash FROM students WHERE email=%s", (email,))

    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if user and check_password(password, user["password_hash"]):
        return user
    return None

# ----------------- APP -----------------
st.set_page_config(page_title="Face Attendance System", layout="wide")

if "user" not in st.session_state:
    st.session_state.user = None
if "role" not in st.session_state:
    st.session_state.role = None

menu = ["Login", "Register", "Forgot Password"]
mode = st.sidebar.selectbox("Menu", menu)
user_type = st.sidebar.radio("I am a", ["student", "teacher"])

# ---------------- REGISTER ----------------
if mode == "Register":
    st.subheader(f"Register as {user_type}")
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")
    full_name = st.text_input("Full Name")
    address = st.text_input("Address")
    branch = st.selectbox("Branch", BRANCHES)

    if user_type == "teacher":
        empid = st.text_input("Employee ID")
        mobile = st.text_input("Mobile Number")
        photo = st.file_uploader("Upload Photo", type=["png", "jpg", "jpeg"])
    else:
        year = st.selectbox("Year", ["1st", "2nd", "3rd", "4th"])
        htno = st.text_input("HT Number")

        photo_option = st.radio("Choose Photo Option", ["Upload", "Capture with Camera"])
        photo = None
        if photo_option == "Upload":
            photo = st.file_uploader("Upload Profile Picture", type=["png", "jpg", "jpeg"])
        elif photo_option == "Capture with Camera":
            picture = st.camera_input("Capture your face")
            if picture:
                img_bytes = picture.getvalue()
                nparr = np.frombuffer(img_bytes, np.uint8)
                frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                encs = face_recognition.face_encodings(frame)
                if encs:
                    save_student_face(htno, full_name, encs[0])
                else:
                    st.error("No face detected! Please try again.")

    if st.button("Register User"):
        conn = get_db_connection()
        cursor = conn.cursor()
        hashed_pw = hash_password(password)

        if user_type == "teacher":
            cursor.execute(
                "INSERT INTO teachers (email, password_hash, full_name, branch, empid, mobile, photo, address) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (email, hashed_pw, full_name, branch, empid, mobile, photo.read() if photo else None, address)
            )
        else:
            cursor.execute(
                "INSERT INTO students (email, password_hash, full_name, year, branch, htno, address, photo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (email, hashed_pw, full_name, year, branch, htno, address, photo.read() if photo else None)
            )
        conn.commit()
        cursor.close()
        conn.close()
        st.success("✅ Registered successfully!")

# ---------------- LOGIN ----------------
elif mode == "Login":
    st.subheader(f"Login as {user_type}")
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")
    if st.button("Login"):
        user = login(email, password, user_type)
        if user:
            st.session_state.user = user
            st.session_state.role = user_type
            # ✅ Toast popup welcome message
            st.toast(f"🎉 Welcome, {user['full_name']}!", icon="👋")
            st.rerun()
        else:
            st.error("❌ Invalid credentials")

# ---------------- STUDENT DASHBOARD ----------------
elif st.session_state.user and st.session_state.role == "student":
    st.title("👤 Student Dashboard")
    student_id = st.session_state.user.get("htno")
    if not student_id:
        st.error("⚠️ No HT Number found. Contact admin.")
        st.stop()

    tab1, tab2 = st.tabs(["📊 Attendance %", "📝 Profile"])

    # Attendance %
    with tab1:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Flexible column detection
        cursor.execute("SHOW COLUMNS FROM attendance")
        cols = [row[0] for row in cursor.fetchall()]
        if "htno" in cols:
            col_name = "htno"
        elif "student_id" in cols:
            col_name = "student_id"
        else:
            st.error("⚠️ Could not find a valid student column in attendance table!")
            st.stop()

        cursor.execute(f"SELECT COUNT(*) FROM attendance WHERE {col_name}=%s", (student_id,))
        total = cursor.fetchone()[0]

        cursor.execute(f"SELECT COUNT(*) FROM attendance WHERE {col_name}=%s AND status='Present'", (student_id,))
        present = cursor.fetchone()[0]

        cursor.close()
        conn.close()

        percent = (present / total * 100) if total > 0 else 0
        st.metric("Attendance %", f"{percent:.2f}%")

    # Profile
    with tab2:
        user = st.session_state.user
        col1, col2 = st.columns([1, 2])

        with col1:
            if user["photo"]:
                img = Image.open(BytesIO(user["photo"]))
                st.image(img, caption="Profile Photo", width=200)
            else:
                st.image("https://via.placeholder.com/150", caption="No Photo")

        with col2:
            st.subheader(user["full_name"])
            st.write(f"📧 Email: {user['email']}")
            st.write(f"🎓 Branch: {user['branch']}")
            st.write(f"📅 Year: {user['year']}")
            st.write(f"🆔 HT Number: {user['htno']}")
    button = st.button("Logout")
    if button:
        st.session_state.user = None
        st.session_state.role = None
        st.rerun()
        st.success("✅ Logged out successfully!")
        
        

# ---------------- TEACHER DASHBOARD ----------------
elif st.session_state.user and st.session_state.role == "teacher":
    st.title("👨‍🏫 Teacher Dashboard")
    tab1, tab2 = st.tabs(["📝 Take Attendance", "📝 Profile"])

    # Profile
    with tab2:
        user = st.session_state.user
        col1, col2 = st.columns([1, 2])

        with col1:
            if user["photo"]:
                img = Image.open(BytesIO(user["photo"]))
                st.image(img, caption="Profile Photo", width=200)
            else:
                st.image("https://via.placeholder.com/150", caption="No Photo")

        with col2:
            st.subheader(user["full_name"])
            st.write(f"📧 Email: {user['email']}")
            st.write(f"🏫 Branch: {user['branch']}")
            st.write(f"🆔 Employee ID: {user['empid']}")
    

    # Take Attendance
    with tab1:
        st.subheader("Take Attendance")
        branch = st.selectbox("Select Branch", BRANCHES)
        date = st.date_input("Select Date", datetime.now())
        if st.button("Start Attendance"):
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT htno, full_name FROM students WHERE branch=%s", (branch,))
            students = cursor.fetchall()

            known_encodings = []
            student_map = {}
            for student in students:
                cursor.execute("SELECT encoding FROM face_encodings WHERE htno=%s", (student["htno"],))
                row = cursor.fetchone()
                if row and row["encoding"]:
                    encoding = np.frombuffer(row["encoding"], dtype=np.float64)
                    known_encodings.append(encoding)
                    student_map[student["htno"]] = student["full_name"]

            cursor.close()
            conn.close()

            if not known_encodings:
                st.error("⚠️ No face encodings found for this branch!")
                st.stop()

            cap = cv2.VideoCapture(0)
            attendance = {student["htno"]: "Absent" for student in students}

            st.info("Press 'q' to stop attendance")

            while True:
                ret, frame = cap.read()
                if not ret:
                    st.error("⚠️ Failed to capture image from camera")
                    break

                small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
                rgb_small_frame = small_frame[:, :, ::-1]

                face_locations = safe_face_recognition(face_recognition.face_locations, rgb_small_frame)
                face_encodings = safe_face_recognition(face_recognition.face_encodings, rgb_small_frame, face_locations)

                for face_encoding in face_encodings:
                    matches = face_recognition.compare_faces(known_encodings, face_encoding)
                    face_distances = face_recognition.face_distance(known_encodings, face_encoding)
                    best_match_index = np.argmin(face_distances) if face_distances.size > 0 else None

                    if best_match_index is not None and matches[best_match_index]:
                        htno = list(student_map.keys())[best_match_index]
                        attendance[htno] = "Present"
                        name = student_map[htno]
                        cv2.putText(frame, f"{name} Present", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    else:
                        cv2.putText(frame, "Unknown", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                cv2.imshow('Attendance', frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            cap.release()
            cv2.destroyAllWindows()
            st.success("Attendance session ended.")
            st.write("Attendance Summary:")
            st.dataframe(attendance)
            conn = get_db_connection()
            cursor = conn.cursor()
            for htno, status in attendance.items():
                cursor.execute(
                    "INSERT INTO attendance (htno, date, status) VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE status=%s",
                    (htno, date, status, status)
                )
            conn.commit()
            cursor.close()
            conn.close()
            st.success("✅ Attendance recorded successfully!")
            
    button = st.button("Logout")
    if button:
        st.session_state.user = None
        st.session_state.role = None
        st.rerun()
        st.success("✅ Logged out successfully!")
        
    
