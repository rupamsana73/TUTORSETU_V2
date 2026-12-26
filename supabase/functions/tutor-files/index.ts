// Only the Render service has the random bearer token. Deploy with its SHA-256
// fingerprint substituted for __TOKEN_DIGEST__. Never put a key in this file.
import { timingSafeEqual } from "node:crypto";
import { createClient } from "npm:@supabase/supabase-js@2.95.3";

const digest = "__TOKEN_DIGEST__";
const bucket = "tutorsetu-uploads";
const maxBytes = 8 * 1024 * 1024;
const respond = (status: number) => new Response(null, { status, headers: {"Cache-Control":"no-store"} });

Deno.serve(async (req) => {
  const key = req.headers.get("x-tutor-key") || "";
  if (!/^[0-9a-f]{64}$/.test(key) || digest.length !== 64) return respond(401);
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key)));
  const expected = Uint8Array.from(digest.match(/../g)!, x => parseInt(x,16));
  if (!timingSafeEqual(hash, expected)) return respond(401);
  const svc = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
    auth: {persistSession: false, autoRefreshToken: false},
  });
  const path = new URL(req.url).searchParams.get("key");
  if (req.method === "POST" && !path) {
    let {data} = await svc.storage.getBucket(bucket);
    if (!data) {
      const added = await svc.storage.createBucket(bucket, {public:false, fileSizeLimit:maxBytes});
      if (added.error) return respond(502);
      data = (await svc.storage.getBucket(bucket)).data;
    }
    return respond(data && data.public === false ? 204 : 409);
  }
  if (!path || !/^(images|verification)\/[0-9a-f]{32}\.(pdf|png|jpe?g|webp)$/.test(path)) return respond(400);
  const store = svc.storage.from(bucket);
  if (req.method === "PUT") {
    if (Number(req.headers.get("content-length")) > maxBytes) return respond(413);
    const bytes = await req.arrayBuffer();
    if (!bytes.byteLength || bytes.byteLength > maxBytes) return respond(413);
    const {error} = await store.upload(path, bytes, {contentType:"application/octet-stream", upsert:false});
    return respond(error ? 502 : 201);
  }
  if (req.method === "DELETE") {
    const {error} = await store.remove([path]);
    return respond(error ? 502 : 204);
  }
  if (req.method === "GET") {
    const {data,error} = await store.download(path);
    if (error) return respond(Number(error.status) === 404 ? 404 : 502);
    return new Response(data, {headers: {"Cache-Control":"private, no-store","Content-Type":"application/octet-stream"}});
  }
  return respond(405);
});
