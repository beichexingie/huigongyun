const fs = require("fs");
const path = require("path");

async function main() {
  const modulePath = process.argv[2];
  const images = process.argv.slice(3);
  if (!modulePath || !images.length) {
    console.log(JSON.stringify([]));
    return;
  }
  const { createWorker } = require(modulePath);
  const rootDir = __dirname;
  const cacheDir = path.join(rootDir, ".tesscache");

  async function runLanguage(langs) {
    let worker = null;
    try {
      worker = await createWorker(langs, 1, {
        // The project carries local traineddata files so the OCR path is
        // offline and reproducible.  gzip:false is required for the raw
        // .traineddata files committed with the sample project.
        langPath: rootDir,
        cachePath: cacheDir,
        gzip: false,
      });
      const rows = [];
      for (const image of images) {
        try {
          const result = await worker.recognize(image);
          rows.push({
            image,
            ok: true,
            language: langs,
            confidence: result.data.confidence || 0,
            text: result.data.text || "",
          });
        } catch (err) {
          rows.push({ image, ok: false, language: langs, confidence: 0, text: "", error: String(err) });
        }
      }
      return rows;
    } finally {
      if (worker) await worker.terminate();
    }
  }

  let rows;
  try {
    rows = await runLanguage("eng+chi_sim");
  } catch (err) {
    // A machine without the local Chinese traineddata can still use the
    // English/numeric pass; the backend will keep the result low-confidence.
    rows = await runLanguage("eng");
    if (rows.length) rows[0].fallback = String(err);
  }
  process.stdout.write(JSON.stringify(rows));
}

main().catch((err) => {
  process.stderr.write(String(err));
  process.exit(1);
});
