// Stitch FamilySearch deep-zoom tiles into one JPEG data URL.
// Run through the browser javascript_tool on a FamilySearch page.
// Edit CONFIG first. Get BASE and LEVEL from a tile URL seen in the network log:
//   <BASE>/image_files/<LEVEL>/<col>_<row>.jpg
// Output: a data:image/jpeg;base64 string. Decode with decode_montage.py.
(async () => {
  const CONFIG = {
    base: "REPLACE_WITH_URL_UP_TO_/image_files",
    level: 13,
    cols: 0,
    rows: 0,
    tile: 256,
    overlap: 1,
    scale: 0.5,
    quality: 0.7,
    crop: null // optional {x, y, w, h} in stitched pixels, before scale
  };
  const bitmaps = [];
  for (let r = 0; r < CONFIG.rows; r++) {
    for (let c = 0; c < CONFIG.cols; c++) {
      const url = `${CONFIG.base}/${CONFIG.level}/${c}_${r}.jpg`;
      const resp = await fetch(url, { credentials: "include" });
      if (!resp.ok) throw new Error(`tile ${c}_${r} failed: ${resp.status}`);
      bitmaps.push({ c, r, bmp: await createImageBitmap(await resp.blob()) });
    }
  }
  const last = bitmaps[bitmaps.length - 1];
  const width = (CONFIG.cols - 1) * CONFIG.tile + last.bmp.width - (CONFIG.cols > 1 ? CONFIG.overlap : 0);
  const height = (CONFIG.rows - 1) * CONFIG.tile + last.bmp.height - (CONFIG.rows > 1 ? CONFIG.overlap : 0);
  const full = new OffscreenCanvas(width, height);
  const fctx = full.getContext("2d");
  for (const { c, r, bmp } of bitmaps) {
    fctx.drawImage(bmp, c * CONFIG.tile - (c > 0 ? CONFIG.overlap : 0), r * CONFIG.tile);
  }
  const src = CONFIG.crop || { x: 0, y: 0, w: width, h: height };
  const out = new OffscreenCanvas(Math.round(src.w * CONFIG.scale), Math.round(src.h * CONFIG.scale));
  out.getContext("2d").drawImage(full, src.x, src.y, src.w, src.h, 0, 0, out.width, out.height);
  const blob = await out.convertToBlob({ type: "image/jpeg", quality: CONFIG.quality });
  const buf = new Uint8Array(await blob.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return "data:image/jpeg;base64," + btoa(bin);
})();
