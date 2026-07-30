const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");


function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}


async function main() {
  const projectRoot = path.resolve(__dirname, "..");
  const resultRoot = path.join(
    projectRoot,
    "output",
    "pdf",
    "1998_Noble_Partially_Saturated_corrected_two_stage",
  );
  const reportPath = path.join(resultRoot, "formula_repair_report.json");
  const outputDirectory = path.join(resultRoot, "formula_comparison");
  fs.mkdirSync(outputDirectory, { recursive: true });

  const report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
  const reviewItems = report.formulas.filter((formula) => formula.action === "review");
  const cards = reviewItems.map((formula) => {
    const sourcePath = pathToFileURL(path.join(resultRoot, formula.crop)).href;
    return `
      <section class="sheet" data-formula="${formula.index}">
        <header>
          <div>
            <p class="eyebrow">FORMULA ${formula.index} · PDF PAGE ${formula.page}</p>
            <h1>原始截图与双模型识别对照</h1>
          </div>
          <span class="status">需要复核</span>
        </header>
        <div class="source-panel">
          <h2>论文原始截图</h2>
          <div class="source-image"><img src="${sourcePath}" alt="Source formula ${formula.index}"></div>
        </div>
        <div class="model-grid">
          <article class="model-card primary">
            <div class="model-title">
              <span class="model-badge">第一阶段</span>
              <h2>PaddleOCR-VL-1.6</h2>
            </div>
            <h3>Markdown / LaTeX 渲染</h3>
            <div class="math-render" data-latex="${escapeHtml(formula.original)}"></div>
            <h3>模型原始输出</h3>
            <pre>${escapeHtml(formula.original)}</pre>
            <p class="issues"><b>检测问题：</b>${escapeHtml(formula.original_quality_issues.join("；") || "无")}</p>
          </article>
          <article class="model-card secondary">
            <div class="model-title">
              <span class="model-badge">第二阶段</span>
              <h2>PP-FormulaNet_plus-L</h2>
            </div>
            <h3>Markdown / LaTeX 渲染</h3>
            <div class="math-render" data-latex="${escapeHtml(formula.candidate)}"></div>
            <h3>模型原始输出</h3>
            <pre>${escapeHtml(formula.candidate)}</pre>
            <p class="issues"><b>检测问题：</b>${escapeHtml(formula.candidate_quality_issues.join("；") || "无")}</p>
          </article>
        </div>
      </section>`;
  }).join("\n");

  const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Formula recognition comparison</title>
  <script>
    window.MathJax = {
      tex: { packages: { '[+]': ['ams'] } },
      svg: { fontCache: 'local' },
      startup: { typeset: false }
    };
  </script>
  <script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; background: #e8edf2; color: #152233; font-family: "Segoe UI", "Microsoft YaHei", sans-serif; }
    .sheet { width: 1540px; min-height: 950px; margin: 28px auto; padding: 42px 48px; background: #fff; border: 1px solid #d8e0e8; box-shadow: 0 12px 35px rgba(20, 36, 55, .12); }
    header { display: flex; align-items: flex-start; justify-content: space-between; padding-bottom: 24px; border-bottom: 3px solid #173a5e; }
    .eyebrow { margin: 0 0 7px; color: #56718d; font-size: 14px; font-weight: 700; letter-spacing: .12em; }
    h1 { margin: 0; font-size: 30px; font-weight: 700; }
    .status { padding: 8px 14px; border-radius: 999px; background: #fff0d8; color: #8a4d00; font-weight: 700; }
    h2 { margin: 0; font-size: 20px; }
    h3 { margin: 20px 0 8px; color: #4e6479; font-size: 14px; letter-spacing: .04em; }
    .source-panel { margin-top: 24px; }
    .source-image { min-height: 120px; margin-top: 12px; padding: 22px; display: flex; align-items: center; justify-content: center; border: 1px solid #cad5df; border-radius: 10px; background: #f7f9fb; }
    .source-image img { max-width: 100%; image-rendering: auto; transform: scale(1.35); }
    .model-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; margin-top: 24px; }
    .model-card { min-width: 0; padding: 22px; border: 1px solid #cbd7e2; border-radius: 12px; }
    .model-card.primary { border-top: 5px solid #2774ae; }
    .model-card.secondary { border-top: 5px solid #6c4ab6; }
    .model-title { display: flex; align-items: center; gap: 12px; }
    .model-badge { padding: 5px 9px; border-radius: 5px; background: #edf2f7; color: #40566c; font-size: 13px; font-weight: 700; }
    .math-render { min-height: 130px; padding: 14px; display: flex; align-items: center; justify-content: center; overflow: auto; border: 1px solid #d9e1e8; border-radius: 8px; background: #fff; font-size: 22px; }
    .math-render mjx-container { width: 100%; max-width: 100%; }
    .math-render mjx-container svg { width: auto; max-width: 100%; height: auto; max-height: 105px; }
    pre { min-height: 118px; max-height: 190px; margin: 0; padding: 14px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; border-radius: 8px; background: #142232; color: #e8f1fa; font: 13px/1.55 Consolas, monospace; }
    .issues { min-height: 44px; margin: 14px 0 0; padding: 10px 12px; border-left: 4px solid #d48a27; background: #fff8ed; color: #704812; font-size: 14px; }
    .render-error { color: #a32121; font: 14px/1.5 Consolas, monospace; }
  </style>
</head>
<body>
${cards}
<script>
  window.addEventListener('load', async () => {
    await MathJax.startup.promise;
    for (const element of document.querySelectorAll('.math-render')) {
      element.textContent = '\\\\[' + element.dataset.latex + '\\\\]';
    }
    try {
      await MathJax.typesetPromise([...document.querySelectorAll('.math-render')]);
    } catch (error) {
      for (const element of document.querySelectorAll('.math-render')) {
        if (!element.querySelector('mjx-container')) {
          element.innerHTML = '<span class="render-error">渲染失败：' + String(error.message || error) + '</span>';
        }
      }
    }
    document.body.dataset.ready = 'true';
  });
</script>
</body>
</html>`;

  const htmlPath = path.join(outputDirectory, "formula-model-comparison.html");
  fs.writeFileSync(htmlPath, html, "utf8");

  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1100 }, deviceScaleFactor: 1.25 });
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "networkidle", timeout: 120000 });
    await page.waitForSelector('body[data-ready="true"]', { timeout: 120000 });
    const sheets = page.locator(".sheet");
    for (let index = 0; index < await sheets.count(); index += 1) {
      const formulaIndex = await sheets.nth(index).getAttribute("data-formula");
      await sheets.evaluateAll((items, activeIndex) => {
        items.forEach((item, itemIndex) => {
          item.style.display = itemIndex === activeIndex ? "block" : "none";
        });
      }, index);
      await page.waitForTimeout(150);
      const activeSheet = page.locator(`.sheet[data-formula="${formulaIndex}"]`);
      await activeSheet.screenshot({
        path: path.join(outputDirectory, `formula-${String(formulaIndex).padStart(3, "0")}-comparison.png`),
      });
    }
  } finally {
    await browser.close();
  }

  console.log(JSON.stringify({ html: htmlPath, formulas: reviewItems.map((item) => item.index) }, null, 2));
}


main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
