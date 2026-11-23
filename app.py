"""工具站 · 文件图片处理 — minimal Flask static server.

All processing is client-side (Canvas API / crypto.subtle in the browser).
No auth, no upload endpoint, no server-side file handling.
"""
from flask import Flask, send_from_directory

app = Flask(__name__, static_folder="static", static_url_path="/static")


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory("static", path)


if __name__ == "__main__":
    # Production entry is start.sh (waitress-serve). This is only a fallback.
    app.run(host="0.0.0.0", port=9090)
