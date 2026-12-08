import { z } from "zod";
import { atlasSchema, type Atlas } from "@/lib/atlas";

export const releaseReferenceSchema = z.object({
  release_id: z.string().min(1),
  sha256: z.string().regex(/^[a-f0-9]{64}$/),
});

export const releasePointerSchema = releaseReferenceSchema.extend({
  previous: releaseReferenceSchema.nullable().optional(),
});

const releaseManifestSchema = z.object({
  release_id: z.string().min(1),
  schema_version: z.string().min(1),
  bytes: z.number().int().nonnegative(),
  sha256: z.string().regex(/^[a-f0-9]{64}$/),
  record_count: z.number().int().nonnegative(),
  synthetic: z.boolean(),
  corpus: z.string(),
});

export type ReleaseReference = z.infer<typeof releaseReferenceSchema>;
export type ReleasePointer = z.infer<typeof releasePointerSchema>;
export type ReleaseManifest = z.infer<typeof releaseManifestSchema>;
export type LoadedRelease = { atlas: Atlas; manifest: ReleaseManifest };

function hex(bytes: ArrayBuffer) {
  return [...new Uint8Array(bytes)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function loadVerifiedRelease(reference: ReleaseReference): Promise<LoadedRelease> {
  const prefix = `/api/releases/${encodeURIComponent(reference.release_id)}/${reference.sha256}`;
  const [manifestResponse, atlasResponse] = await Promise.all([
    fetch(`${prefix}/manifest.json`),
    fetch(`${prefix}/atlas.json`),
  ]);
  if (!manifestResponse.ok || !atlasResponse.ok) {
    throw new Error(`Release ${reference.release_id} could not be loaded.`);
  }

  const [manifestValue, atlasBytes] = await Promise.all([
    manifestResponse.json() as Promise<unknown>,
    atlasResponse.arrayBuffer(),
  ]);
  const manifest = releaseManifestSchema.parse(manifestValue);
  const digest = hex(await crypto.subtle.digest("SHA-256", atlasBytes));
  if (manifest.release_id !== reference.release_id || manifest.sha256 !== reference.sha256
      || manifest.bytes !== atlasBytes.byteLength || digest !== reference.sha256) {
    throw new Error(`Release ${reference.release_id} failed manifest verification.`);
  }

  const atlas = atlasSchema.parse(JSON.parse(new TextDecoder().decode(atlasBytes)));
  if (atlas.release_id !== reference.release_id || atlas.schema_version !== manifest.schema_version
      || atlas.synthetic !== manifest.synthetic || atlas.corpus !== manifest.corpus
      || atlas.coverage.works !== manifest.record_count) {
    throw new Error(`Release ${reference.release_id} does not match its manifest.`);
  }
  return { atlas, manifest };
}
