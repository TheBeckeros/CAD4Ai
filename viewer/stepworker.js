// Reads a STEP file off the page's main thread, so the page stays responsive while a large assembly loads.
// Same reader and settings as on the page (occt-import-js, stepparse.js): part names, assembly paths and face
// numbers do not change. In: {id, buf: ArrayBuffer}  Out: {id, parts} (see stepparse.js) or {id, error}.
const OCCT_CDN = 'https://cdn.jsdelivr.net/npm/occt-import-js@0.0.23/dist/';
let occt = null;

self.onmessage = async e => {
  const { id, buf } = e.data;
  try {
    if (!occt) {
      importScripts('stepparse.js', OCCT_CDN + 'occt-import-js.js');
      occt = self.occtimportjs({ locateFile: f => OCCT_CDN + f });
    }
    const o = await occt;
    const parts = self.cad4aiParseStep(o.ReadStepFile(new Uint8Array(buf), self.CAD4AI_STEP_PARAMS));
    const transfer = [];
    for (const p of parts) transfer.push(p.positions.buffer, p.index.buffer, ...(p.normals ? [p.normals.buffer] : []));
    self.postMessage({ id, parts }, transfer);
  } catch (err) {
    self.postMessage({ id, error: String(err?.message || err) });
  }
};
