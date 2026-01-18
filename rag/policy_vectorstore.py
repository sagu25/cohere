"""
Real RAG System with Cohere Embeddings + ChromaDB Vector Store

This implements proper RAG with:
- Text chunking (splits large documents into smaller pieces)
- Embeddings (converts text to vectors using Cohere)
- Vector Store (stores and searches vectors using ChromaDB)
- Semantic Search (finds similar meaning, not just keywords)
"""

import os
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_cohere import CohereEmbeddings
from langchain_chroma import Chroma
from config.settings import RAG_CONFIG, COHERE_API_KEY, EMBEDDING_MODEL
from database.db_connection import db

# Vector store directory
VECTORSTORE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "vectorstore")


class PolicyRAG:
    """
    RAG system for retrieving company policies using:
    - Cohere embeddings (semantic understanding)
    - ChromaDB vector store (efficient similarity search)
    - Chunking (handles large documents)
    """

    def __init__(self):
        self.chunk_size = RAG_CONFIG.get("chunk_size", 500)
        self.chunk_overlap = RAG_CONFIG.get("chunk_overlap", 100)
        self.top_k = RAG_CONFIG.get("top_k", 3)

        # Initialize text splitter for chunking
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""]
        )

        # Initialize Cohere embeddings
        self.embeddings = CohereEmbeddings(
            model=EMBEDDING_MODEL,
            cohere_api_key=COHERE_API_KEY
        )

        # Initialize vector store
        self.vectorstore = None
        self._initialize_vectorstore()

    def _initialize_vectorstore(self):
        """Initialize or load existing vector store"""
        try:
            # Create vectorstore directory if not exists
            os.makedirs(VECTORSTORE_DIR, exist_ok=True)

            # Try to load existing vectorstore
            if os.path.exists(os.path.join(VECTORSTORE_DIR, "chroma.sqlite3")):
                print("Loading existing vector store...")
                self.vectorstore = Chroma(
                    persist_directory=VECTORSTORE_DIR,
                    embedding_function=self.embeddings,
                    collection_name="policies"
                )
                print(f"Loaded vector store with {self.vectorstore._collection.count()} chunks")
            else:
                # Create new vectorstore and load policies
                print("Creating new vector store...")
                self._load_and_embed_policies()

        except Exception as e:
            print(f"Error initializing vector store: {e}")
            self.vectorstore = None

    def _load_and_embed_policies(self):
        """Load policies from database, chunk them, and create embeddings"""
        try:
            # Fetch policies from database
            query = "SELECT policy_id, policy_name, policy_type, policy_content, doc_id FROM policies"
            results = db.fetch_all(query)

            if not results:
                print("No policies found in database")
                # Create empty vectorstore
                self.vectorstore = Chroma(
                    persist_directory=VECTORSTORE_DIR,
                    embedding_function=self.embeddings,
                    collection_name="policies"
                )
                return

            all_chunks = []

            for row in results:
                policy_id, policy_name, policy_type, policy_content, doc_id = row

                # Skip if no content
                if not policy_content:
                    continue

                # Create document
                doc = Document(
                    page_content=policy_content,
                    metadata={
                        "policy_id": policy_id,
                        "policy_name": policy_name,
                        "policy_type": policy_type,
                        "doc_id": doc_id or ""
                    }
                )

                # Chunk the document
                chunks = self.text_splitter.split_documents([doc])

                # Add chunk index to metadata
                for i, chunk in enumerate(chunks):
                    chunk.metadata["chunk_index"] = i
                    chunk.metadata["total_chunks"] = len(chunks)

                all_chunks.extend(chunks)

            print(f"Created {len(all_chunks)} chunks from {len(results)} policies")

            # Create vector store with embeddings
            if all_chunks:
                print("Creating embeddings (this may take a moment)...")
                self.vectorstore = Chroma.from_documents(
                    documents=all_chunks,
                    embedding=self.embeddings,
                    persist_directory=VECTORSTORE_DIR,
                    collection_name="policies"
                )
                print(f"Vector store created with {len(all_chunks)} embedded chunks")
            else:
                self.vectorstore = Chroma(
                    persist_directory=VECTORSTORE_DIR,
                    embedding_function=self.embeddings,
                    collection_name="policies"
                )

        except Exception as e:
            print(f"Error loading policies: {e}")
            raise

    def query_policies(self, query: str, policy_type: str = None, top_k: int = None):
        """
        Query policies using semantic similarity search

        Args:
            query: Natural language query (e.g., "What is the salary for engineers?")
            policy_type: Optional filter by policy type
            top_k: Number of results to return

        Returns:
            List of Document objects with relevant policy chunks
        """
        k = top_k or self.top_k

        if not self.vectorstore:
            print("Warning: Vector store not initialized, returning empty results")
            return []

        try:
            # Build filter if policy_type specified
            filter_dict = None
            if policy_type:
                filter_dict = {"policy_type": policy_type}

            # Perform semantic similarity search
            results = self.vectorstore.similarity_search(
                query=query,
                k=k,
                filter=filter_dict
            )

            print(f"Found {len(results)} relevant chunks for query: '{query[:50]}...'")
            return results

        except Exception as e:
            print(f"Error querying policies: {e}")
            return []

    def query_with_scores(self, query: str, policy_type: str = None, top_k: int = None):
        """
        Query policies and return results with similarity scores

        Args:
            query: Natural language query
            policy_type: Optional filter
            top_k: Number of results

        Returns:
            List of (Document, score) tuples
        """
        k = top_k or self.top_k

        if not self.vectorstore:
            return []

        try:
            filter_dict = {"policy_type": policy_type} if policy_type else None

            results = self.vectorstore.similarity_search_with_score(
                query=query,
                k=k,
                filter=filter_dict
            )

            return results

        except Exception as e:
            print(f"Error querying with scores: {e}")
            return []

    def add_policy(self, policy_id: str, policy_name: str, policy_type: str,
                   policy_content: str, doc_id: str = None):
        """Add a new policy to the vector store"""
        try:
            # Create document
            doc = Document(
                page_content=policy_content,
                metadata={
                    "policy_id": policy_id,
                    "policy_name": policy_name,
                    "policy_type": policy_type,
                    "doc_id": doc_id or ""
                }
            )

            # Chunk the document
            chunks = self.text_splitter.split_documents([doc])

            # Add chunk metadata
            for i, chunk in enumerate(chunks):
                chunk.metadata["chunk_index"] = i
                chunk.metadata["total_chunks"] = len(chunks)

            # Add to vector store
            if self.vectorstore:
                self.vectorstore.add_documents(chunks)
                print(f"Added policy {policy_id} ({len(chunks)} chunks)")

        except Exception as e:
            print(f"Error adding policy: {e}")

    def refresh_vectorstore(self):
        """Refresh the entire vector store from database"""
        print("Refreshing vector store...")

        try:
            # Delete existing vectorstore
            if os.path.exists(VECTORSTORE_DIR):
                import shutil
                shutil.rmtree(VECTORSTORE_DIR)

            # Recreate
            self._initialize_vectorstore()
            print("Vector store refreshed successfully")

        except Exception as e:
            print(f"Error refreshing vector store: {e}")

    def get_stats(self):
        """Get vector store statistics"""
        if not self.vectorstore:
            return {"status": "not initialized", "chunks": 0}

        try:
            count = self.vectorstore._collection.count()
            return {
                "status": "active",
                "chunks": count,
                "embedding_model": EMBEDDING_MODEL,
                "chunk_size": self.chunk_size,
                "chunk_overlap": self.chunk_overlap
            }
        except:
            return {"status": "error", "chunks": 0}


# Global RAG instance (lazy initialization)
_policy_rag = None


def get_policy_rag():
    """Get or create the PolicyRAG instance"""
    global _policy_rag
    if _policy_rag is None:
        _policy_rag = PolicyRAG()
    return _policy_rag


# Proxy class for backward compatibility
class PolicyRAGProxy:
    """Proxy class for lazy initialization of PolicyRAG"""
    def __getattr__(self, name):
        return getattr(get_policy_rag(), name)


policy_rag = PolicyRAGProxy()
