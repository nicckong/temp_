import re
kw = {"stability": r"穩定|死機|當機|太卡|容易卡|crash|lag|stable|斷線|不暢|閃退",
      "reliable/secure": r"可靠|安全|保安|reliable|secure|safe|私隱"}
for name, pat in kw.items():
    ii = [i for i in idx if re.search(pat, rows["verbatim"].iloc[i], re.I)]
    print(name, len(ii))
    for lab, S_ in (("MDRi", A), (PVX, B)):
        print("  ", lab, {c: sum(c in S_[i] for i in ii) for c in ("2.1", "2.3", "2.5", "1")})