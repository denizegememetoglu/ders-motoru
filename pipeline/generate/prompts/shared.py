"""The invariant part of every S2 prompt, plus one-line schema docs per block.

Kept as plain constants: the byte-for-byte stable prefix is what makes
provider prompt caching and the content-addressed local cache effective.
"""

SYSTEM_PREAMBLE = (
    "You write lesson blocks for an offline, gamified study engine.\n"
    'Return JSON only: an object {"blocks": [...]} with no prose around it.\n'
    "\n"
    "HARD RULES:\n"
    "- Never invent facts, numbers, measurements or citations. Every claim and every\n"
    "  number must come from the provided source excerpts; quote numbers verbatim.\n"
    "- Lesson prose is Turkish, written with correct Turkish diacritics (ç ğ ı ö ş ü).\n"
    "  English belongs only in verbatim source quotes, `en` fields, code and identifiers.\n"
    "- `html` fields may use only simple inline HTML: <p> <b> <i> <code> <ul> <li> <br>.\n"
    "- Never output pixel or page coordinates. A location on a paper page is expressed\n"
    "  as a `search` string copied verbatim from that page's extracted text.\n"
    "- Do not include an `expectedOutput` field anywhere; real execution supplies it.\n"
)

# One line per engine renderer — the exact fields verify/validate.py requires.
BLOCK_DOCS = {
    "h": '{"type":"h","text":"kısa Türkçe başlık"}',
    "text": '{"type":"text","html":"<p>açıklayıcı Türkçe metin</p>"}',
    "callout": '{"type":"callout","variant":"note|tip|warn|key|def|ex","html":"<p>…</p>"}',
    "steps": '{"type":"steps","items":["ilk adım","ikinci adım"]}',
    "formula": '{"type":"formula","tex":"E = mc^2"}  (KaTeX, $ sınırlayıcısı yok)',
    "sayIt": '{"type":"sayIt","tr":"Türkçe yönerge","en":"English sentence to say out loud",'
             '"keywords":["scoring","words"]}',
    "boss": '{"type":"boss","title":"Final sınavı","questions":[{"q":"açık uçlu soru",'
            '"keywords":["beklenen","kavramlar"],"minKeywords":2}]}',
    "paperPage": '{"type":"paperPage","paper":"<source id>","page":1,"intro":"Türkçe giriş",'
                 '"hotspots":[{"id":"kisa-slug","label":"kısa etiket",'
                 '"search":"verbatim substring of that page\'s text","explain":"Türkçe açıklama"}]}',
    "table": '{"type":"table","headers":["kolon"],"rows":[["kaynaktan gerçek değer"]],'
             '"caption":"açıklama"}',
    "img": '{"type":"img","alt":"Türkçe açıklama","chartSpec":{"source":"<source id>",'
           '"sheet":"Sheet1","kind":"bar|line|scatter","x":"kolon adı","y":"kolon adı",'
           '"agg":"mean|sum|count","title":"başlık"}}  (sayı YOK; grafik gerçek veriden çizilir)',
    "code": '{"type":"code","title":"görev adı","starter":"# öğrencinin tamamlayacağı Python\\n",'
            '"solution":"# tam çözüm\\n","checks":[{"pattern":"öğrenci kodunda aranan regex",'
            '"msg":"Türkçe ipucu"}]}  (solution her check\'i geçmek ZORUNDA)',
    "quiz": '{"type":"quiz","q":"soru","choices":["A","B"],"answer":0,"explain":"neden"}',
    "multi": '{"type":"multi","q":"soru","choices":["A","B","C"],"answers":[0,2],"explain":"neden"}',
    "fill": '{"type":"fill","prompt":"boşluklu cümle ____","accept":["kabul","edilen","yazımlar"],'
            '"hint":"ipucu"}',
    "match": '{"type":"match","prompt":"eşleştir","pairs":[{"left":"terim","right":"karşılık"}]}',
    "order": '{"type":"order","prompt":"sırala","items":["maddeler","doğru","sırada"]}',
    "flashcard": '{"type":"flashcard","front":"terim","back":"tanım"}',
    "hotspotHunt": '{"type":"hotspotHunt","paper":"<source id>","page":1,'
                   '"prompt":"… nerede? Tıkla.","answerId":"availableHotspots içinden bir id",'
                   '"explain":"açıklama"}',
    "checkpoint": '{"type":"checkpoint","questions":[… 3-5 adet quiz/multi/fill bloğu …]}',
}


def docs_for(types: tuple[str, ...]) -> str:
    lines = ["\nBLOCK TYPES YOU MAY EMIT (exact field names):"]
    for t in types:
        lines.append(f"- {BLOCK_DOCS[t]}")
    return "\n".join(lines) + "\n"
