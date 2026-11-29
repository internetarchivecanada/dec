#!/bin/bash
p=$1
B="https://web.archive.org/cdx/search/cdx?url=pdf.usaid.gov/pdf_docs/&matchType=prefix&from=20250120&filter=statuscode:200&filter=mimetype:application/pdf&fl=urlkey,timestamp,original,length,digest"
for i in 1 2 3 4; do curl -sf -m 300 "$B&page=$p" > post/$p.txt && exit 0; sleep $((i*5)); done
echo "fail $p"
