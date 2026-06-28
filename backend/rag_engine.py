import os
import re
from pathlib import Path
from typing import List, Dict, Any

import requests
import chromadb
from chromadb.config import Settings

# Document parsers
import PyPDF2
import docx


CHROMA_DIR = Path("../data/chroma_db")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL_NAME = os.getenv("OLLAMA_MODEL", "llama3.2")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
CHUNK_SIZE = 800
CHUNK_OVERLAP = 150

# LLM provider for answer generation: "ollama" (local OR Ollama Cloud) or "claude".
# Embeddings ALWAYS use the local Ollama endpoint (nomic-embed-text) — small & fast.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
CLAUDE_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-4-8")

# Generation endpoint — defaults to the local Ollama server, but can point at
# Ollama Cloud (https://ollama.com) with an API key to offload large models.
GEN_URL = os.getenv("GEN_URL", OLLAMA_URL).rstrip("/")
GEN_MODEL = os.getenv("GEN_MODEL", MODEL_NAME)
GEN_API_KEY = os.getenv("GEN_API_KEY", "")


class RAGEngine:
    def __init__(self):
        self.model_name = CLAUDE_MODEL if LLM_PROVIDER == "claude" else GEN_MODEL
        self.embed_model = EMBED_MODEL
        self._anthropic = None  # lazy-initialised Anthropic client

        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=str(CHROMA_DIR),
            settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(
            name="documents",
            metadata={"hnsw:space": "cosine"}
        )

    # ─── Ollama helpers ────────────────────────────────────────────────────────

    def check_ollama(self) -> bool:
        try:
            r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    def _embed(self, text: str) -> List[float]:
        r = requests.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": self.embed_model, "prompt": text},
            timeout=60
        )
        r.raise_for_status()
        return r.json()["embedding"]

    def _generate(self, prompt: str) -> str:
        if LLM_PROVIDER == "claude":
            return self._generate_claude(prompt)
        return self._generate_ollama(prompt)

    def _generate_ollama(self, prompt: str) -> str:
        headers = {}
        if GEN_API_KEY:
            headers["Authorization"] = f"Bearer {GEN_API_KEY}"
        r = requests.post(
            f"{GEN_URL}/api/generate",
            json={
                "model": GEN_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.2, "num_ctx": 4096}
            },
            headers=headers,
            timeout=180
        )
        r.raise_for_status()
        return r.json()["response"]

    def _generate_claude(self, prompt: str) -> str:
        import anthropic

        if self._anthropic is None:
            # reads ANTHROPIC_API_KEY from the environment
            self._anthropic = anthropic.Anthropic()

        resp = self._anthropic.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=4096,
            system=(
                "أنت مساعد متخصص في اختبار مواد البناء والجودة الهندسية (QA/QC) "
                "والتسجيل الجيوتقني وتفتيش المواقع. اتبع التعليمات الواردة في رسالة المستخدم بدقة."
            ),
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(b.text for b in resp.content if b.type == "text").strip()

    # ─── Document parsing ──────────────────────────────────────────────────────

    def _parse_pdf(self, path: str) -> str:
        text = []
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    text.append(t)
        return "\n".join(text)

    def _parse_docx(self, path: str) -> str:
        doc = docx.Document(path)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    def _parse_txt(self, path: str) -> str:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    def _parse(self, path: str) -> str:
        ext = Path(path).suffix.lower()
        if ext == ".pdf":
            return self._parse_pdf(path)
        elif ext == ".docx":
            return self._parse_docx(path)
        elif ext == ".txt":
            return self._parse_txt(path)
        raise ValueError(f"نوع الملف مش مدعوم: {ext}")

    # ─── Chunking ──────────────────────────────────────────────────────────────

    def _chunk(self, text: str) -> List[str]:
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        chunks, start = [], 0
        while start < len(text):
            end = start + CHUNK_SIZE
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk.strip())
            start += CHUNK_SIZE - CHUNK_OVERLAP
        return chunks

    # ─── Document management ───────────────────────────────────────────────────

    def add_document(self, path: str, filename: str):
        # Remove old version if exists
        self.delete_document(filename)

        raw = self._parse(path)
        if not raw.strip():
            raise ValueError("الملف فاضي أو مش قابل للقراءة")

        chunks = self._chunk(raw)
        if not chunks:
            raise ValueError("مفيش محتوى بعد التقطيع")

        ids, embeddings, documents, metadatas = [], [], [], []
        for i, chunk in enumerate(chunks):
            chunk_id = f"{filename}__chunk_{i}"
            emb = self._embed(chunk)
            ids.append(chunk_id)
            embeddings.append(emb)
            documents.append(chunk)
            metadatas.append({"source": filename, "chunk": i})

        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

    def delete_document(self, filename: str):
        existing = self.collection.get(
            where={"source": filename}
        )
        if existing["ids"]:
            self.collection.delete(ids=existing["ids"])

    def list_documents(self) -> List[str]:
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        return sorted(set(m["source"] for m in all_meta if m))

    def get_doc_count(self) -> int:
        return len(self.list_documents())

    # ─── RAG query ─────────────────────────────────────────────────────────────

    def ask(self, question: str) -> Dict[str, Any]:
        if self.get_doc_count() == 0:
            return {
                "answer": "⚠️ لم يتم رفع أي مستندات بعد. يرجى رفع ملفات PDF أو DOCX أو TXT أولاً.",
                "sources": []
            }

        q_emb = self._embed(question)
        results = self.collection.query(
            query_embeddings=[q_emb],
            n_results=min(5, self.collection.count()),
            include=["documents", "metadatas", "distances"]
        )

        chunks = results["documents"][0]
        metas = results["metadatas"][0]
        distances = results["distances"][0]

        # Filter low-relevance chunks (cosine distance > 0.6)
        filtered = [
            (c, m) for c, m, d in zip(chunks, metas, distances) if d < 0.6
        ]

        if not filtered:
            return {
                "answer": "⚠️ لم أجد معلومات كافية في المستندات للإجابة على هذا السؤال.",
                "sources": []
            }

        context_parts = []
        sources = []
        for chunk, meta in filtered:
            src = meta["source"]
            context_parts.append(f"[من: {src}]\n{chunk}")
            if src not in sources:
                sources.append(src)

        context = "\n\n---\n\n".join(context_parts)

        prompt = f"""أنت مساعد متخصص في اختبار مواد البناء والجودة الهندسية (QA/QC) والتسجيل الجيوتقني وتفتيش المواقع.
أجب على السؤال بناءً فقط على المعلومات الموجودة في المستندات التالية.
إذا لم تجد الإجابة في المستندات، قل ذلك بوضوح.
أجب باللغة العربية بشكل مفصل ومنظم.

المستندات:
{context}

السؤال: {question}

الإجابة:"""

        answer = self._generate(prompt)

        return {
            "answer": answer.strip(),
            "sources": sources
        }
