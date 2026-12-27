import { Blob as NodeBlob, File as NodeFile } from "node:buffer";
import "@testing-library/jest-dom/vitest";

// jsdom replaces globalThis.FormData/File with its own classes, which Node 20+'s
// Undici fetch does not serialize as multipart/form-data. Restore Node's native
// FormData and convert jsdom File values in append() to NodeFile so multipart
// headers include the filename consistently across Node 20–26.
const probe = new Response("--b--\r\n", {
  headers: { "content-type": "multipart/form-data; boundary=b" },
});
const NativeFormData = (await probe.formData()).constructor as typeof FormData;

if (NativeFormData && globalThis.FormData !== NativeFormData) {
  const origAppend = NativeFormData.prototype.append as (
    this: FormData,
    name: string,
    value: string | Blob,
    fileName?: string,
  ) => void;
  NativeFormData.prototype.append = function (name: string, value: string | Blob, fileName?: string) {
    if (value && typeof value === "object" && !(value instanceof NodeBlob)) {
      const f = value as File;
      const native = new NodeFile(["%PDF-1.4"], fileName ?? f.name ?? "file", {
        type: f.type || "application/octet-stream",
      });
      return origAppend.call(this, name, native as unknown as Blob);
    }
    if (typeof value === "string") {
      return origAppend.call(this, name, value);
    }
    return fileName !== undefined
      ? origAppend.call(this, name, value, fileName)
      : origAppend.call(this, name, value);
  };
  globalThis.FormData = NativeFormData;
}
