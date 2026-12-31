"""Make places.tsv.gz from GeoNames (https://www.geonames.org, CC BY 4.0): python tools/places.py FOLDER
FOLDER holds cities1000.zip and countryInfo.txt from https://download.geonames.org/export/dump/"""
import gzip, json, sys, zipfile
from pathlib import Path

src = Path(sys.argv[1])
countries = {p[0]: p[4] for p in (x.split('\t') for x in (src / 'countryInfo.txt').read_text(encoding='utf-8').splitlines() if x and x[0] != '#')}
rows, zones = [], {}
for x in zipfile.ZipFile(src / 'cities1000.zip').read('cities1000.txt').decode('utf-8').splitlines():
    p = x.split('\t')
    if p[7] not in ('PPLX', 'PPLH', 'PPLQ', 'PPLW', 'PPLCH'):        # not parts of a town, nor places that are gone
        rows.append((p[1], p[8], f'{float(p[4]):.2f}', f'{float(p[5]):.2f}', str(zones.setdefault(p[17], len(zones)))))
text = json.dumps({'source': 'GeoNames, geonames.org, CC BY 4.0', 'countries': countries, 'zones': list(zones)}, ensure_ascii=False)
text += '\n' + ''.join('\t'.join(r) + '\n' for r in sorted(rows, key=lambda r: (r[1], r[0])))
(Path(__file__).resolve().parent.parent / 'places.tsv.gz').write_bytes(gzip.compress(text.encode('utf-8'), 9, mtime=0))
print(len(rows), 'towns')
