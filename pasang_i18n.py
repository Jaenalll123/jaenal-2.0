from pathlib import Path

WEB = Path("web")
TAG = '<script src="/i18n-dict.js?v=1"></script>\n<script src="/i18n.js?v=1"></script>\n'

for f in sorted(WEB.glob("*.html")):
    s = f.read_text(encoding="utf-8")
    if "i18n.js" in s:
        continue
    if '<script src="/auth-ui.js"></script>' in s:
        s = s.replace('<script src="/auth-ui.js"></script>',
                      TAG + '<script src="/auth-ui.js"></script>')
    elif "</body>" in s:
        s = s.replace("</body>", TAG + "</body>")
    else:
        s = s + "\n" + TAG
    f.write_text(s, encoding="utf-8")
    print("ditambah:", f.name)
