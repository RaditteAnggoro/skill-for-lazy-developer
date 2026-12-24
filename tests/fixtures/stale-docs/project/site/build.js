// Builds the Markdown files in docs/ into plain HTML pages under site/out/.
const fs = require("fs");
const http = require("http");
const path = require("path");

const source = path.join(__dirname, "..", "docs");
const out = path.join(__dirname, "out");

function escape(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
}

function build() {
  fs.mkdirSync(out, { recursive: true });
  for (const name of fs.readdirSync(source).filter((n) => n.endsWith(".md"))) {
    const body = escape(fs.readFileSync(path.join(source, name), "utf8"));
    fs.writeFileSync(path.join(out, name.replace(/\.md$/, ".html")), `<pre>${body}</pre>\n`);
  }
}

build();
if (process.argv.includes("--watch")) {
  fs.watch(source, build);
}
if (process.argv.includes("--serve")) {
  http
    .createServer((req, res) => {
      const file = path.join(out, path.basename(req.url === "/" ? "usage.html" : req.url));
      fs.readFile(file, (error, data) => {
        res.writeHead(error ? 404 : 200, { "Content-Type": "text/html" });
        res.end(error ? "not found" : data);
      });
    })
    .listen(4173);
}
