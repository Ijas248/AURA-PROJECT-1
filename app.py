from flask import Flask, render_template, request, send_file, redirect
from database import init_db, get_db
import whisper
import os
import re
from collections import Counter
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListItem, ListFlowable
from docx import Document

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

model = whisper.load_model("small")


# =========================
# PHASE 2.1 – SUMMARY
# =========================
def generate_summary(transcript):
    sentences = re.split(r'(?<=[.!?]) +', transcript)

    keywords = [
        "decide", "decided", "deadline", "will", "should",
        "issue", "problem", "testing", "plan"
    ]

    points = []
    for s in sentences:
        if any(k in s.lower() for k in keywords) and len(s.split()) > 5:
            points.append(s.strip())

    if not points:
        points = sentences[:3]

    return points[:5]


# =========================
# PHASE 2.2 – ACTION ITEMS
# =========================
def generate_action_items(sentences):
    actions = []

    for s in sentences:
        if any(w in s.lower() for w in ["will", "should", "must"]):
            who = "Team"
            who_match = re.match(r"([A-Z][a-z]+)", s)
            if who_match:
                who = who_match.group(0)

            when_match = re.search(r"(today|tomorrow|next week|this week|by [a-z]+)", s.lower())
            when = when_match.group(0) if when_match else "soon"

            action = re.sub(r"(will|should|must)", "", s, flags=re.IGNORECASE).strip()
            actions.append(f"• {who} → {action} → {when}")

    return actions


@app.route("/")
def home():
    return redirect("/meeting")


@app.route("/meeting")
def meeting():
    return render_template("meeting.html")


@app.route("/history")
def history():
    db = get_db()
    meetings = db.execute("SELECT * FROM meetings ORDER BY id DESC").fetchall()
    db.close()
    return render_template("history.html", meetings=meetings)


@app.route("/upload_audio", methods=["POST"])
def upload_audio():
    audio = request.files.get("audio")
    if not audio:
        return redirect("/meeting")

    audio_filename = audio.filename
    audio_path = os.path.join(UPLOAD_FOLDER, audio_filename)
    audio.save(audio_path)

    start_time = datetime.now()

    result = model.transcribe(audio_path)
    transcript = result["text"]

    word_count = len(transcript.split())
    duration = round(word_count / 130, 2)  # estimated minutes
    meeting_time = start_time.strftime("%Y-%m-%d %H:%M:%S")

    sentences = re.split(r'(?<=[.!?]) +', transcript)

    summary = "\n".join(f"• {p}" for p in generate_summary(transcript))
    action_items = "\n".join(generate_action_items(sentences))

    words = re.findall(r'\b[a-zA-Z]{4,}\b', transcript.lower())
    key_points = ", ".join([w for w, _ in Counter(words).most_common(5)])

    db = get_db()
    db.execute("""
        INSERT INTO meetings 
        (transcript, summary, key_points, action_items, meeting_time, duration, word_count, audio_file)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        transcript,
        summary,
        key_points,
        action_items,
        meeting_time,
        duration,
        word_count,
        audio_filename
    ))
    db.commit()
    db.close()

    return render_template(
        "meeting.html",
        transcript=transcript,
        summary=summary,
        key_points=key_points,
        action_items=action_items,
        meeting_time=meeting_time,
        duration=duration,
        word_count=word_count,
        audio_file=audio_filename
    )


@app.route("/export/pdf/<int:meeting_id>")
def export_pdf(meeting_id):
    db = get_db()
    m = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    db.close()

    if not m:
        return redirect("/history")

    path = os.path.join(BASE_DIR, f"meeting_{meeting_id}.pdf")
    styles = getSampleStyleSheet()

    story = [
        Paragraph("<b>AURA Meeting Report</b>", styles["Title"]),
        Spacer(1, 12),
        Paragraph("<b>Metadata</b>", styles["Heading2"]),
        Paragraph(f"Date & Time: {m['meeting_time']}", styles["BodyText"]),
        Paragraph(f"Duration: {m['duration']} minutes", styles["BodyText"]),
        Paragraph(f"Word Count: {m['word_count']}", styles["BodyText"]),
        Paragraph(f"Audio File: {m['audio_file']}", styles["BodyText"]),
        Spacer(1, 12),
        Paragraph("<b>Summary</b>", styles["Heading2"]),
        Paragraph(m["summary"].replace("\n", "<br/>"), styles["BodyText"]),
        Spacer(1, 12),
        Paragraph("<b>Action Items</b>", styles["Heading2"]),
        ListFlowable([
            ListItem(Paragraph(i, styles["BodyText"]))
            for i in m["action_items"].split("\n") if i.strip()
        ])
    ]

    SimpleDocTemplate(path, pagesize=A4).build(story)
    return send_file(path, as_attachment=True)
@app.route("/analytics")
def analytics():
    db = get_db()

    total_meetings = db.execute(
        "SELECT COUNT(*) as count FROM meetings"
    ).fetchone()["count"]

    avg_duration = db.execute(
        "SELECT AVG(duration) as avg FROM meetings"
    ).fetchone()["avg"]

    avg_word_count = db.execute(
        "SELECT AVG(word_count) as avg FROM meetings"
    ).fetchone()["avg"]

    total_actions = db.execute(
        "SELECT SUM(LENGTH(action_items) - LENGTH(REPLACE(action_items, '\n', '')) + 1) as total FROM meetings"
    ).fetchone()["total"]

    db.close()

    return render_template(
        "analytics.html",
        total_meetings=total_meetings,
        avg_duration=round(avg_duration or 0, 2),
        avg_word_count=int(avg_word_count or 0),
        total_actions=total_actions or 0
    )


@app.route("/delete/<int:meeting_id>")
def delete_meeting(meeting_id):
    db = get_db()
    db.execute("DELETE FROM meetings WHERE id=?", (meeting_id,))
    db.commit()
    db.close()
    return redirect("/history")


# 🔥 IMPORTANT: DB INIT ON START
init_db()

if __name__ == "__main__":
    app.run(debug=True)
