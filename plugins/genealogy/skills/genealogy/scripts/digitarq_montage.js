// Run in the browser on an open Digitarq page (javascript_tool).
// Replace FIRST_IMAGE_ID with the fileId of image 1 of the volume before running.
// Crop boxes below are tuned for 2250 x 1500 images with two margin columns; adjust for other books.
window.__base = FIRST_IMAGE_ID;

const REF_W = 2250;
const REF_H = 1500;
const LEFT = { x: 281, y: 150, w: 214, h: 1275 };
const RIGHT = { x: 1159, y: 150, w: 190, h: 1275 };
const SCALE = 0.55;

// Margin strips of n consecutive images starting at image number start, joined in one picture.
window.__m = async (start, n) => {
  const cw = Math.round((LEFT.w + RIGHT.w) * SCALE);
  const ch = Math.round(LEFT.h * SCALE);
  const c = document.createElement('canvas');
  c.width = cw * n;
  c.height = ch;
  const x = c.getContext('2d');
  x.fillStyle = '#fff';
  x.fillRect(0, 0, c.width, c.height);
  for (let i = 0; i < n; i++) {
    const id = window.__base + start + i - 1;
    const b = await (await fetch('/rdigital/dissemination?fileId=' + id)).blob();
    const im = await createImageBitmap(b);
    const sx = im.width / REF_W;
    const sy = im.height / REF_H;
    x.drawImage(im, LEFT.x * sx, LEFT.y * sy, LEFT.w * sx, LEFT.h * sy, i * cw, 0, LEFT.w * SCALE, ch);
    x.drawImage(im, RIGHT.x * sx, RIGHT.y * sy, RIGHT.w * sx, RIGHT.h * sy, i * cw + LEFT.w * SCALE, 0, RIGHT.w * SCALE, ch);
  }
  return c.toDataURL('image/jpeg', 0.6);
};

// One full page (image number n) at scale s.
window.__f = async (n, s) => {
  const b = await (await fetch('/rdigital/dissemination?fileId=' + (window.__base + n - 1))).blob();
  const im = await createImageBitmap(b);
  const c = document.createElement('canvas');
  c.width = im.width * s;
  c.height = im.height * s;
  c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.6);
};
