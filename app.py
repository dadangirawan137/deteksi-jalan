import os
import time
import uuid
import logging
from datetime import datetime
import cv2
import numpy as np
import tensorflow as tf
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input
from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pymongo import MongoClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("API_PUPR")

app = FastAPI(title="Sistem Deteksi Kerusakan Jalan - Dinas PUPR")

os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
templates = Jinja2Templates(directory="templates")

MONGO_URI = "mongodb+srv://dadangirawan137_db_user:K84OOJykDikMK4HG@cluster0.ztsw9zq.mongodb.net/"
client = MongoClient(MONGO_URI)
db = client["db_pupr_bali"]

col_laporan = db["laporan_masuk"]
col_prediksi = db["hasil_prediksi"]

# Muat Model CNN Fine-Tuned
model = tf.keras.models.load_model("model_cnn_jalan.h5")
KELAS_LABEL = ["Baik", "Rusak Ringan", "Rusak Berat"]

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = round((time.time() - start_time) * 1000, 2)
    logger.info(f"{request.method} {request.url.path} - Status: {response.status_code} ({process_time} ms)")
    return response

def preprocess_image(image_bytes):
    nparr = np.frombuffer(image_bytes, np.uint8)
    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        return None
    img_resized = cv2.resize(img_bgr, (224, 224))
    img_rgb = cv2.cvtColor(img_resized, cv2.COLOR_BGR2RGB)
    img_preprocessed = preprocess_input(img_rgb.astype(np.float32))
    return np.expand_dims(img_preprocessed, axis=0)

@app.get("/", response_class=HTMLResponse)
async def halaman_input(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")

@app.get("/dashboard", response_class=HTMLResponse)
async def halaman_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html")

@app.post("/api/predict")
async def predict_road_damage(
    file: UploadFile = File(...),
    kecamatan: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    keterangan: str = Form("")
):
    if file.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
        raise HTTPException(status_code=400, detail="Format file harus JPG atau PNG.")

    image_bytes = await file.read()
    processed_img = preprocess_image(image_bytes)
    if processed_img is None:
        raise HTTPException(status_code=400, detail="File gambar rusak atau tidak terbaca.")

    ext = os.path.splitext(file.filename)[1] or ".jpg"
    nama_file_unik = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join("uploads", nama_file_unik)
    with open(file_path, "wb") as f:
        f.write(image_bytes)

    # Prediksi CNN + Penyesuaian Bobot Sensitivitas Kelas Tengah (Rusak Ringan)
    raw_preds = model.predict(processed_img)[0]
    
    # Beri bobot pengali 1.45x pada kelas Rusak Ringan agar retakan tidak tenggelam oleh kelas Baik/Berat
    calibrated_scores = np.array([
        float(raw_preds[0]),         # Baik
        float(raw_preds[1]) * 1.45,  # Rusak Ringan (dinaikkan sensitivitasnya)
        float(raw_preds[2]) * 1.15   # Rusak Berat
    ])
    probs = calibrated_scores / np.sum(calibrated_scores)

    idx_kelas = int(np.argmax(probs))
    hasil_kelas = KELAS_LABEL[idx_kelas]
    confidence = round(float(probs[idx_kelas]) * 100, 2)

    logger.info(
        f"Mentah: [Baik:{raw_preds[0]:.2f}, Ringan:{raw_preds[1]:.2f}, Berat:{raw_preds[2]:.2f}] "
        f"=> Hasil Akhir: {hasil_kelas} ({confidence}%)"
    )

    laporan_id = str(uuid.uuid4())
    waktu_sekarang = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    col_laporan.insert_one({
        "laporan_id": laporan_id,
        "file_gambar": f"/uploads/{nama_file_unik}",
        "kecamatan": kecamatan,
        "lokasi": {"lat": latitude, "lng": longitude},
        "keterangan": keterangan,
        "waktu_lapor": waktu_sekarang
    })

    prioritas = "Tinggi (Segera Perbaiki)" if hasil_kelas == "Rusak Berat" else (
                "Sedang (Jadwalkan)" if hasil_kelas == "Rusak Ringan" else "Rendah (Kondisi Baik)")
    
    col_prediksi.insert_one({
        "laporan_id": laporan_id,
        "kecamatan": kecamatan,
        "kelas_kerusakan": hasil_kelas,
        "confidence": confidence,
        "rekomendasi_prioritas": prioritas,
        "waktu_prediksi": waktu_sekarang
    })

    return {
        "status": "sukses",
        "laporan_id": laporan_id,
        "kelas_kerusakan": hasil_kelas,
        "confidence": confidence,
        "rekomendasi": prioritas,
        "gambar_url": f"/uploads/{nama_file_unik}"
    }

@app.get("/api/reports")
async def get_all_reports():
    pipeline = [
        {
            "$lookup": {
                "from": "hasil_prediksi",
                "localField": "laporan_id",
                "foreignField": "laporan_id",
                "as": "prediksi"
            }
        },
        {"$unwind": "$prediksi"},
        {"$project": {"_id": 0, "prediksi._id": 0}},
        {"$sort": {"waktu_lapor": -1}}
    ]
    data = list(col_laporan.aggregate(pipeline))
    return {"total": len(data), "data": data}

@app.get("/api/stats")
async def get_dashboard_stats():
    pipeline = [
        {
            "$group": {
                "_id": "$kecamatan",
                "total_laporan": {"$sum": 1},
                "rusak_berat": {"$sum": {"$cond": [{"$eq": ["$kelas_kerusakan", "Rusak Berat"]}, 1, 0]}},
                "rusak_ringan": {"$sum": {"$cond": [{"$eq": ["$kelas_kerusakan", "Rusak Ringan"]}, 1, 0]}},
                "baik": {"$sum": {"$cond": [{"$eq": ["$kelas_kerusakan", "Baik"]}, 1, 0]}}
            }
        },
        {"$sort": {"rusak_berat": -1, "rusak_ringan": -1}}
    ]
    hasil_agregasi = list(col_prediksi.aggregate(pipeline))
    return {"statistik_kecamatan": hasil_agregasi}