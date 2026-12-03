import httpx
from google.genai import errors, types

from .. import config
from . import gemini

BATCH = 50


class EmbedUnavailable(Exception):
    pass


def _prefixed(text: str, input_type: str) -> str:
    # gemini-embedding-2 ไม่มี task_type ต้องบอกงานเป็นคำนำหน้าข้อความ
    if input_type == "query":
        return f"task: search result | query: {text}"
    return f"title: none | text: {text}"


def embed(texts: list[str], input_type: str) -> list[list[float]]:
    """input_type: 'document' ตอนเก็บเอกสาร, 'query' ตอนถาม (และตอนเทียบคำถามกับคำถาม)"""
    vectors = []
    try:
        client = gemini.client()
        for start in range(0, len(texts), BATCH):
            # ต้องห่อแต่ละข้อความเป็น Content ไม่งั้นจะได้ vector รวมตัวเดียว
            contents = [types.Content(parts=[types.Part.from_text(text=_prefixed(t, input_type))])
                        for t in texts[start:start + BATCH]]
            res = client.models.embed_content(
                model=config.EMBED_MODEL,
                contents=contents,
                config=types.EmbedContentConfig(output_dimensionality=config.EMBED_DIM),
            )
            vectors += [e.values for e in res.embeddings]
    except (gemini.MissingKey, errors.APIError, httpx.HTTPError) as exc:
        raise EmbedUnavailable(str(exc)[:300]) from exc
    if len(vectors) != len(texts):
        raise EmbedUnavailable(f"ได้ vector {len(vectors)} จากข้อความ {len(texts)}")
    return vectors
