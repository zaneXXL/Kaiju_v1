const path = require("node:path");
const { pathToFileURL } = require("node:url");

async function main() {
  const htmlPath = process.argv[2];
  const pdfPath = process.argv[3];
  if (!htmlPath || !pdfPath) {
    console.error("Usage: node render_master_reference_pdf.cjs <input.html> <output.pdf>");
    process.exit(2);
  }

  const playwrightPath = path.resolve(__dirname, "../../gui/node_modules/playwright");
  const { chromium } = require(playwrightPath);
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1240, height: 1754 }, deviceScaleFactor: 1 });
  await page.goto(pathToFileURL(path.resolve(htmlPath)).href, { waitUntil: "networkidle" });
  await page.emulateMedia({ media: "print" });
  await page.pdf({
    path: path.resolve(pdfPath),
    format: "A4",
    printBackground: true,
    preferCSSPageSize: true,
    margin: { top: "12mm", right: "11mm", bottom: "12mm", left: "11mm" },
  });
  await browser.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

