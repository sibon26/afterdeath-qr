import os
import io
import uuid
from datetime import datetime
from dotenv import load_dotenv

from flask import Flask, render_template, request, send_file, abort
from pymongo import MongoClient
from bson import ObjectId
import gridfs
import qrcode

# Load environment variables from .env file
load_dotenv()

# Load config
MONGO_URI = "mongodb+srv://SibonDcosta:dcosta26@cluster0.ecs8qzr.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0"
DB_NAME = "afterdeath_qr"

# 👇 Change BASE_URL to your LAN IP so phones can access
BASE_URL = "http://192.168.78.1:5000"

if not MONGO_URI:
    raise RuntimeError("MONGO_URI not set in .env file")

# Flask app
app = Flask(__name__, template_folder="templates", static_folder="static")
app.config['MAX_CONTENT_LENGTH'] = 300 * 1024 * 1024  # 300MB limit

# MongoDB + GridFS
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db["memories"]
fs = gridfs.GridFS(db)
people = db.people

def save_file_to_gridfs(file_storage, prefix="file"):
    """Save uploaded file to GridFS and return file ObjectId."""
    if not file_storage or file_storage.filename == "":
        return None
    filename = f"{prefix}_{uuid.uuid4().hex}_{file_storage.filename}"
    file_id = fs.put(file_storage.stream, filename=filename, content_type=file_storage.mimetype)
    return file_id

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/create", methods=["POST"])
def create_memory():
    # Form fields
    name = request.form.get("name", "").strip()
    age = request.form.get("age", "").strip()
    dob = request.form.get("dob", "").strip()
    place = request.form.get("place", "").strip()
    bio = request.form.get("bio", "").strip()

    if not name:
        return "Name is required", 400

    # Files
    photo_id = save_file_to_gridfs(request.files.get("photo"), prefix="photo")
    image_ids = [save_file_to_gridfs(im, prefix="img") for im in request.files.getlist("images") if im.filename]
    video_ids = [save_file_to_gridfs(v, prefix="vid") for v in request.files.getlist("videos") if v.filename]

    # Insert person record
    res = people.insert_one({
        "name": name,
        "age": age,
        "dob": dob,
        "place": place,
        "bio": bio,
        "photo_id": photo_id,
        "image_ids": image_ids,
        "video_ids": video_ids,
        "created_at": datetime.utcnow()
    })
    doc_id = str(res.inserted_id)

    # Memory page URL
    memory_url = f"{BASE_URL}/memory/{doc_id}"

    # Generate QR code
    qr = qrcode.QRCode(box_size=12, border=4)
    qr.add_data(memory_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    # Save QR to GridFS
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    qr_file_id = fs.put(buf, filename=f"qr_{doc_id}.png", content_type="image/png")

    # Update person document with QR info
    people.update_one({"_id": ObjectId(doc_id)}, {"$set": {"qr_file_id": qr_file_id, "memory_url": memory_url}})

    return render_template("result.html", qr_id=str(qr_file_id), memory_url=memory_url, person_id=doc_id)

@app.route("/qr/<qr_id>")
def serve_qr(qr_id):
    try:
        qr_file = fs.get(ObjectId(qr_id))
    except Exception:
        abort(404)
    return send_file(io.BytesIO(qr_file.read()), mimetype=qr_file.content_type, download_name=qr_file.filename)

@app.route("/file/<file_id>")
def serve_file(file_id):
    try:
        f = fs.get(ObjectId(file_id))
    except Exception:
        abort(404)
    return send_file(io.BytesIO(f.read()), mimetype=f.content_type, download_name=f.filename)

@app.route("/memory/<doc_id>")
def memory(doc_id):
    try:
        doc = people.find_one({"_id": ObjectId(doc_id)})
    except Exception:
        doc = None
    if not doc:
        return "Memory not found", 404

    # Prepare output for template
    out = {
        "id": str(doc.get("_id")),
        "name": doc.get("name"),
        "age": doc.get("age"),
        "dob": doc.get("dob"),
        "place": doc.get("place"),
        "bio": doc.get("bio"),
        "photo_id": str(doc.get("photo_id")) if doc.get("photo_id") else None,
        "image_ids": [str(i) for i in doc.get("image_ids", [])],
        "video_ids": [str(i) for i in doc.get("video_ids", [])],
        "memory_url": doc.get("memory_url")
    }
    return render_template("memory.html", person=out)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

