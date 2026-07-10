from app.services.rag import chunk_text, cosine_similarity, _hash_embedding


def test_chunk_text_overlap():
    text = " ".join(f"word{i}" for i in range(200))
    chunks = chunk_text(text, chunk_size=80, overlap=20)
    assert len(chunks) > 1
    assert all(chunks)


def test_hash_embedding_normalized():
    vec = _hash_embedding("hello meeting notes")
    assert len(vec) == 256
    norm = sum(v * v for v in vec) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_cosine_identical():
    a = [1.0, 0.0, 0.0]
    assert abs(cosine_similarity(a, a) - 1.0) < 1e-9
