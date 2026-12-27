// Photos are made smaller in the browser before they are uploaded, only to save time and data (about 2600 pixels,
// turned the right way up). The server makes every picture anew anyway: size, thumbnail, no metadata. A picture
// the browser cannot read (HEIC in some browsers) is sent as it is; the server then says what to do.
const SIDE = 2600;

async function draw(source: ImageBitmap, side: number): Promise<string> {
  const scale = Math.min(1, side / Math.max(source.width, source.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(source.width * scale));
  canvas.height = Math.max(1, Math.round(source.height * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("no canvas");
  ctx.fillStyle = "#ffffff"; // transparent parts of a PNG become white, not black
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.9);
}

/** The picture to upload, as a data URL; `side`: the longer side in pixels at most. */
export async function photoForUpload(file: File, side = SIDE): Promise<string> {
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return readDataUrl(file);
  }
  try {
    return await draw(bitmap, side);
  } finally {
    bitmap.close();
  }
}

export function readDataUrl(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(String(reader.result)));
    reader.addEventListener("error", () => reject(reader.error));
    reader.readAsDataURL(file);
  });
}
