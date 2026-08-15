# ders-motoru

Offline, oyunlaştırılmış ders uygulaması üreteci. 3 katman:
**engine/** (tarayıcı, ES modülleri, buildless) · **pipeline/** (ingest→outline→generate→
resolve→verify→build) · **courses/** (kurs başına tipli JSON içerik — gitignored).

## İçerik üretimi: LLM = Claude Code

Bu repoda harici LLM API'si gerekmez. `DERS_LLM_API_KEY` / `DERS_LLM_BASE_URL`
ayarlanırsa `ders gen` OpenAI-uyumlu bir uca gider; ayarlanmazsa **içeriği doğrudan
Claude Code yazar**. Akış:

1. Kullanıcı kaynakları bırakır → `./ders new <slug>` + `./ders add <slug> <dosyalar>`
   (PDF/XLSX/metin ingest edilir, `sources/manifest.json` çıkar).
2. Claude, kaynakları okuyup `courses/<slug>/modules/*.json` dosyalarını elle yazar
   (blok şemaları: `pipeline/verify/validate.py` REQUIRED tablosu; 19 tip).
3. `./ders doctor <slug>` — şema, cevap anahtarı, hotspot, kod check'leri, diyakritik
   drift. Hatalar sıfırlanmadan devam etme.
4. `./ders build <slug>` → `content/manifest.json` + `./ders serve` ile 127.0.0.1'de aç.

Claude içerik yazarken kurallar:
- Sayı uydurma yok: her sayısal iddia kaynaktan gelir; emin değilsen bloğu
  `needsHuman` işaretle.
- Türkçe metinde diyakritik düşürme (validate.py bunu error yapar).
- Her modülde 1 checkpoint, ≥3 puanlı görev; `estMinutes` zorunlu.
- `code` bloklarında `solution` kendi `checks` regex'lerini geçmeli,
  `starter != solution`.

## Sert kurallar

- Çalışma anında sıfır network; server sadece 127.0.0.1'e bind eder, asla 0.0.0.0.
- `courses/`, `data/`, `engine/vendor/` asla commit edilmez (`tests/fixtures/` edilir).
- Commit öncesi `python3 scripts/check_domain_residue.py` temiz olmalı
  (kurs/alan adı kalıntısı denetimi).
- Python: `uv run` (in-project 3.12). Testler: `uv run pytest` + `node --test`.

## Komutlar

`./ders new|add|gen|doctor|build|serve|stats|review|import-legacy` — hepsi
`./ders <komut> --help`.
