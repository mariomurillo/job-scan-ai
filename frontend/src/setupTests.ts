import { File as NodeFile } from "node:buffer";
import "@testing-library/jest-dom/vitest";

// jsdom replaces globalThis.FormData and globalThis.File with its own classes,
// which breaks Node 20+'s Undici multipartFormDataParser (used by MSW v2).
const probe = new Response("--b--\r\n", {
  headers: { "content-type": "multipart/form-data; boundary=b" },
});
const NativeFormData = (await probe.formData()).constructor as typeof FormData;
if (NativeFormData) globalThis.FormData = NativeFormData;
globalThis.File = NodeFile as unknown as typeof File;
