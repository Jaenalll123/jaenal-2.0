const path = require("path");

const KIT = process.env.LO_KIT_PATH;
if (!KIT) {
  console.error("LO_KIT_PATH belum diset");
  process.exit(2);
}
const { createConverter } = require(KIT);

(async () => {
  const input = path.resolve(process.argv[2]);
  const out = path.resolve(process.argv[3]);
  const dpi = Number(process.argv[4] || 110);
  const converter = await createConverter({
    timeoutMs: 600000,
    fontFallbacks: [
      ["Gilroy", "Arial", "Segoe UI", "Calibri", "DejaVu Sans", "Liberation Sans"],
      ["Gilroy ExtraBold", "Arial Black", "Arial", "Segoe UI"],
      ["Gilroy Light", "Arial", "Segoe UI", "Calibri"],
    ],
  });
  try {
    const hasil = await converter.renderImages({ inputPath: input, outputDir: out, dpi });
    console.log(JSON.stringify(hasil));
  } finally {
    await converter.dispose();
  }
})().catch((e) => {
  console.error(String(e && e.message ? e.message : e));
  process.exit(1);
});
