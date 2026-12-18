import { deflateSync } from 'node:zlib';
import { mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, dirname } from 'node:path';

const dir = join(dirname(fileURLToPath(import.meta.url)), '../src-tauri/icons');
mkdirSync(dir, { recursive: true });
const crc = b => {
  let c = 0xffffffff;
  for (const n of b) {
    c ^= n;
    for (let k = 0; k < 8; k++) c = (c >>> 1) ^ ((c & 1) ? 0xedb88320 : 0);
  }
  return (c ^ 0xffffffff) >>> 0;
};
function chunk(type, data) {
  const t = Buffer.from(type), size = Buffer.alloc(4), check = Buffer.alloc(4);
  size.writeUInt32BE(data.length); check.writeUInt32BE(crc(Buffer.concat([t, data])));
  return Buffer.concat([size, t, data, check]);
}
const n = 256, pixels = Buffer.alloc((n * 4 + 1) * n);
const points = [[38,137],[80,137],[105,78],[142,177],[169,112],[217,112]];
function distance(x, y, a, b) {
  const dx = b[0]-a[0], dy = b[1]-a[1];
  const t = Math.max(0, Math.min(1, ((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)));
  return Math.hypot(x-a[0]-t*dx, y-a[1]-t*dy);
}
for (let y=0;y<n;y++) for (let x=0;x<n;x++) {
  const i=y*(n*4+1)+1+x*4;
  const corner = Math.hypot(Math.max(32-x,0,x-223), Math.max(32-y,0,y-223)) <= 32;
  const line = points.slice(1).some((p,j) => distance(x,y,points[j],p)<7);
  const color = line ? [20,75,56] : [164,229,189];
  pixels[i]=color[0]; pixels[i+1]=color[1]; pixels[i+2]=color[2]; pixels[i+3]=corner?255:0;
}
const ihdr=Buffer.alloc(13); ihdr.writeUInt32BE(n,0); ihdr.writeUInt32BE(n,4); ihdr[8]=8; ihdr[9]=6;
const png=Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',ihdr),chunk('IDAT',deflateSync(pixels)),chunk('IEND',Buffer.alloc(0))]);
writeFileSync(join(dir,'icon.png'),png);
const ico=Buffer.alloc(22); ico.writeUInt16LE(1,2); ico.writeUInt16LE(1,4);
ico.writeUInt16LE(1,10); ico.writeUInt16LE(32,12); ico.writeUInt32LE(png.length,14); ico.writeUInt32LE(22,18);
writeFileSync(join(dir,'icon.ico'),Buffer.concat([ico,png]));
