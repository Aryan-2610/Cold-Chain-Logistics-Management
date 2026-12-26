import os
import hashlib
import json
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
import pypdf

from pinecone import Pinecone, ServerlessSpec
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from langchain_core.documents import Document

#supress windows symlink warning
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"]="true"

#path resolution and setup
script_dir=Path(__file__).resolve().parent
project_root=script_dir.parent
load_dotenv(project_root/".env")

PINECONE_API_KEY=os.getenv("PINECONE_API_KEY")

if not PINECONE_API_KEY:
    raise ValueError("missing pinecone api")

cache_dir=project_root/"data"/"cache"
cache_dir.mkdir(parents=True,exist_ok=True)
HASH_CACHE_FILE=cache_dir/"ingestion_hash_cache.json"

hash_cache={}
if HASH_CACHE_FILE.exists():
    try:
        with open(HASH_CACHE_FILE,"r") as f:
            hash_cache=json.load(f)
    except Exception:
        hash_cache={}

# 2. DYNAMIC ENVIRONMENT ROUTING
# ============================================================
EMBEDDINGS_MODEL_SETTING = os.getenv("Embeddings_model", "LOCAL").strip().upper()

if EMBEDDINGS_MODEL_SETTING == "OPENAI":
    print("🤖 Mode: Utilizing Cloud OpenAI Embeddings (1536 Dim)...")
    embeddings = OpenAIEmbeddings()
    INDEX_NAME = "fde-sop-index-openai"  # Isolated OpenAI Index
    TARGET_DIMENSION = 1536
else:
    # Read the explicit model identifier casing string from the .env parameters
    local_model_target = os.getenv("Local_Embedding_Model", "BAAI/bge-m3").strip()
    print(f"💻 Mode: Local Fallback Settings Activated. Launching [{local_model_target}]...")
    from langchain_huggingface import HuggingFaceEmbeddings
    embeddings = HuggingFaceEmbeddings(
        model_name=local_model_target,   # Passes parameter dynamically
        model_kwargs={'device': 'mps'}
    )
    INDEX_NAME = "fde-sop-index-local"   # Isolated Local Index
    TARGET_DIMENSION = 1024


# ============================================================
# 3. PINECONE PROVISIONING
# ============================================================
print(f"Connecting to Pinecone Index Target: [{INDEX_NAME}]...")
pc = Pinecone(api_key=PINECONE_API_KEY)

existing_indexes = pc.list_indexes().names()

# Self-healing verification in case an index was created with a wrong legacy dimension
if INDEX_NAME in existing_indexes:
    desc = pc.describe_index(INDEX_NAME)
    if desc.dimension != TARGET_DIMENSION:
        print(f"⚠️ Fixing tracking: Purging mismatched {desc.dimension}-dim index [{INDEX_NAME}]...")
        pc.delete_index(INDEX_NAME)
        existing_indexes = [name for name in existing_indexes if name != INDEX_NAME]

if INDEX_NAME not in existing_indexes:
    print(f"Provisioning new Pinecone index: [{INDEX_NAME}] (Dim: {TARGET_DIMENSION})...")
    pc.create_index(
        name=INDEX_NAME,
        dimension=TARGET_DIMENSION,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1")
    )

index_client = pc.Index(INDEX_NAME)
vector_store = PineconeVectorStore(index_name=INDEX_NAME, embedding=embeddings)
# ============================================================
# 4. MULTI-FORMAT DOCUMENT PARSING & CHUNKING
# ============================================================
def parse_and_chunk_document(file_path: Path) -> list[Document]:
    ext = file_path.suffix.lower()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True,
    )

    if ext == ".md":
        content = file_path.read_text(encoding="utf-8", errors="replace")
        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "header_1"),
                ("##", "header_2"),
                ("###", "header_3"),
            ],
            strip_headers=False,
        )
        header_docs = header_splitter.split_text(content)
        chunks = text_splitter.split_documents(header_docs) if header_docs else []
    elif ext == ".txt":
        content = file_path.read_text(encoding="utf-8", errors="replace")
        chunks = text_splitter.create_documents([content]) if content.strip() else []
    elif ext == ".pdf":
        reader = pypdf.PdfReader(str(file_path))
        page_docs: list[Document] = []
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                page_docs.append(
                    Document(page_content=page_text, metadata={"page": page_num})
                )
        chunks = text_splitter.split_documents(page_docs) if page_docs else []
    elif ext == ".csv":
        df = pd.read_csv(file_path)
        rows_text = df.to_string(index=False)
        chunks = text_splitter.create_documents([rows_text]) if rows_text.strip() else []
    elif ext in {".xlsx", ".xls"}:
        sheets = pd.read_excel(file_path, sheet_name=None)
        sheet_docs: list[Document] = []
        for sheet_name, df in sheets.items():
            sheet_text = df.to_string(index=False)
            if sheet_text.strip():
                sheet_docs.append(
                    Document(
                        page_content=sheet_text,
                        metadata={"sheet_name": str(sheet_name)},
                    )
                )
        chunks = text_splitter.split_documents(sheet_docs) if sheet_docs else []
    else:
        raise ValueError(f"Unsupported file extension: {ext}")

    return [doc for doc in chunks if doc.page_content and doc.page_content.strip()]


# ============================================================
# 5. INCREMENTAL PIPELINE WITH BATCHING
# ============================================================
POLICY_DIR = project_root / "data" / "policy"
SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".csv", ".xlsx", ".xls"}

# Scan all supported policy files currently on disk
current_files: dict[str, Path] = {}
if POLICY_DIR.exists():
    for file_path in POLICY_DIR.iterdir():
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            current_files[file_path.name] = file_path

print(f"Found {len(current_files)} supported policy file(s) in [{POLICY_DIR}].")

# ------------------------------------------------------------
# A. Handle Deleted Files
# ------------------------------------------------------------
cached_file_names = set(hash_cache.keys())
current_file_names = set(current_files.keys())
deleted_files = cached_file_names - current_file_names

cache_modified = False
updated_cache = dict(hash_cache)

for filename in deleted_files:
    print(f"🗑️ Removing deleted file from Pinecone: [{filename}]...")
    index_client.delete(filter={"source_file": filename})
    updated_cache.pop(filename, None)
    cache_modified = True

# ------------------------------------------------------------
# B. Handle New / Modified Files
# ------------------------------------------------------------
BATCH_SIZE = 100

for filename, file_path in current_files.items():
    # Compute MD5 content hash
    file_bytes = file_path.read_bytes()
    file_hash = hashlib.md5(file_bytes).hexdigest()

    # Skip unchanged files
    if hash_cache.get(filename) == file_hash:
        print(f"⏭️ Unchanged, skipping: [{filename}]")
        continue

    print(f"🔄 Processing new/updated file: [{filename}]...")
    try:
        # Remove stale vectors for this file if it previously existed
        if filename in hash_cache:
            index_client.delete(filter={"source_file": filename})

        chunks = parse_and_chunk_document(file_path)
        if not chunks:
            print(f"⚠️ No valid chunks extracted from [{filename}], skipping.")
            continue

        # Attach metadata and build deterministic explicit IDs
        ids: list[str] = []
        for idx, chunk in enumerate(chunks):
            chunk.metadata["source_file"] = filename
            chunk.metadata["format"] = file_path.suffix.lower().lstrip(".")
            chunk.metadata["document_type"] = "compliance_sop"
            ids.append(f"{filename}::chunk_{idx}")

        # Upload in batches to avoid Pinecone rate/payload limits
        for i in range(0, len(chunks), BATCH_SIZE):
            batch_docs = chunks[i : i + BATCH_SIZE]
            batch_ids = ids[i : i + BATCH_SIZE]
            vector_store.add_documents(documents=batch_docs, ids=batch_ids)

        updated_cache[filename] = file_hash
        cache_modified = True
        print(f"✅ Ingested {len(chunks)} chunk(s) from [{filename}].")

    except Exception as e:
        print(f"❌ Failed to ingest [{filename}]: {e}")
        # Do not commit this file's new hash to cache so it retries next run
        if filename in hash_cache:
            updated_cache[filename] = hash_cache[filename]
        else:
            updated_cache.pop(filename, None)

# ------------------------------------------------------------
# C. Sync Hash Cache to Disk
# ------------------------------------------------------------
if cache_modified:
    HASH_CACHE_FILE.write_text(json.dumps(updated_cache, indent=2), encoding="utf-8")
    print(f"💾 Updated hash cache saved to [{HASH_CACHE_FILE}].")
else:
    print("✨ Pinecone index is already up to date.")