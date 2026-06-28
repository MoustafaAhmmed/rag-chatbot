import os
import shutil
from pathlib import Path
from typing import List

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from rag_engine import RAGEngine

app = FastAPI(title="RAG Chatbot - Material Testing")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("../data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

rag = RAGEngine()

# Serve frontend
app.mount("/static", StaticFiles(directory="../frontend"), name="static")

@app.get("/")
def root():
    return FileResponse("../frontend/index.html")

class QuestionRequest(BaseModel):
    question: str

class QuestionResponse(BaseModel):
    answer: str
    sources: List[str]

@app.post("/ask", response_model=QuestionResponse)
async def ask_question(req: QuestionRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="السؤال فاضي")
    
    try:
        result = rag.ask(req.question)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    uploaded = []
    errors = []

    for file in files:
        ext = Path(file.filename).suffix.lower()
        if ext not in [".pdf", ".docx", ".txt"]:
            errors.append(f"{file.filename}: نوع الملف مش مدعوم")
            continue

        dest = UPLOAD_DIR / file.filename
        with open(dest, "wb") as f:
            shutil.copyfileobj(file.file, f)

        try:
            rag.add_document(str(dest), file.filename)
            uploaded.append(file.filename)
        except Exception as e:
            errors.append(f"{file.filename}: {str(e)}")

    return {
        "uploaded": uploaded,
        "errors": errors,
        "total_docs": rag.get_doc_count()
    }

@app.get("/documents")
def list_documents():
    return {"documents": rag.list_documents(), "total": rag.get_doc_count()}

@app.delete("/documents/{filename}")
def delete_document(filename: str):
    try:
        rag.delete_document(filename)
        file_path = UPLOAD_DIR / filename
        if file_path.exists():
            file_path.unlink()
        return {"message": f"تم حذف {filename}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
def health():
    ollama_ok = rag.check_ollama()
    return {
        "status": "ok",
        "ollama": "متصل ✅" if ollama_ok else "مش متصل ❌",
        "model": rag.model_name,
        "docs_count": rag.get_doc_count()
    }
