import numpy as np
import pytest

from config.engine_config import SegmentConfig
from models.enums import MaskLabel
from services.representation.chunker import build_chunks
from services.representation.vector_index import VectorIndex
from services.representation.windows import build_windows
from tests.doc_factory import make_doc, original_text


def _count(text):
    return len(text.split()) * 4 // 3


def test_windows_skip_masked_sentences_and_respect_limits():
    doc = make_doc("a.docx", original_text(1, 10))
    doc.sentences[0].mask = MaskLabel.TEMPLATE
    build_windows(doc, SegmentConfig(), _count)
    assert doc.windows
    assert all(0 not in w.sentence_ids for w in doc.windows)
    assert all(len(w.sentence_ids) <= 3 for w in doc.windows)


def test_short_transcript_gets_one_whole_window():
    doc = make_doc("clip.mp4", "Margins fell sharply last year.")
    build_windows(doc, SegmentConfig(), _count)
    assert len(doc.windows) == 1


def test_chunks_cover_every_sentence_with_overlap():
    doc = make_doc("b.docx", original_text(2, 40))
    build_chunks(doc, SegmentConfig(), _count)
    covered = {i for c in doc.chunks for i in c.sentence_ids}
    assert covered == set(range(len(doc.sentences)))
    assert all(c.n_tokens <= SegmentConfig().chunk_max_tokens for c in doc.chunks)
    assert set(doc.chunks[0].sentence_ids) & set(doc.chunks[1].sentence_ids)


@pytest.mark.parametrize("use_faiss", [True, False])
def test_range_search_matches_brute_force(use_faiss):
    rng = np.random.default_rng(0)
    vecs = rng.normal(size=(50, 16)).astype(np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    index = VectorIndex(16, use_faiss=use_faiss)
    index.add(vecs)
    hits = index.range_search(vecs[:3], 0.3)
    brute = vecs[:3] @ vecs.T
    for i in range(3):
        expected = {int(j) for j in np.nonzero(brute[i] >= 0.3)[0]}
        assert {j for j, _ in hits[i]} == expected
        assert all(abs(c - brute[i, j]) < 1e-5 for j, c in hits[i])


def test_dot_product_of_normalised_vectors_is_cosine():
    a, b = np.array([3.0, 4.0]), np.array([4.0, 3.0])
    cos = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
    assert np.isclose((a / np.linalg.norm(a)) @ (b / np.linalg.norm(b)), cos)
